/* safety_loop.c - critical path: wakes every PERIOD ms, records wake-up lateness.
 * With -H it also writes a heartbeat to shared memory for the guardian.
 * Usage: safety_loop [-p ms] [-d s] [-l deadline_us] [-r prio] [-o csv] [-H shm_name] */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "hb.h"
#include "parse_args.h"

#define NS_PER_SEC 1000000000LL

static int ts_to_ns(const struct timespec *t, int64_t *value)
{
    if (t->tv_sec < 0 || t->tv_nsec < 0 || t->tv_nsec >= NS_PER_SEC ||
        (uint64_t)t->tv_sec > ((uint64_t)INT64_MAX - (uint64_t)t->tv_nsec) / NS_PER_SEC) {
        errno = EOVERFLOW;
        return -1;
    }
    *value = (int64_t)t->tv_sec * NS_PER_SEC + t->tv_nsec;
    return 0;
}

static void ns_to_ts(int64_t ns, struct timespec *t)
{
    t->tv_sec = ns / NS_PER_SEC;
    t->tv_nsec = ns % NS_PER_SEC;
}

static int cmp_i64(const void *a, const void *b)
{
    int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
    return (x > y) - (x < y);
}

/* Percentile on a sorted array (nearest-rank). */
static int64_t pct(const int64_t *sorted, size_t n, double p)
{
    size_t idx = (size_t)((p / 100.0) * (double)n);
    if (idx >= n) idx = n - 1;
    return sorted[idx];
}

/* A requested real-time policy must be applied or the run is invalid. */
static int set_realtime(int prio)
{
    struct sched_param sp;
    memset(&sp, 0, sizeof sp);
    sp.sched_priority = prio;
    int rc = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
    if (rc != 0) {
        fprintf(stderr, "RUN INVALID: SCHED_FIFO priority %d not applied (%s)\n",
                prio, strerror(rc));
        return -1;
    }
    fprintf(stderr, "SCHED_FIFO priority %d applied\n", prio);
    return 0;
}

int main(int argc, char **argv)
{
    long period_ms = 10, duration_s = 10, deadline_us = 1000;
    int rt_prio = 0;
    const char *out = NULL;
    int opt;

    const char *hbname = NULL;

    while ((opt = getopt(argc, argv, "p:d:l:r:o:H:")) != -1) {
        switch (opt) {
        case 'p':
            if (parse_long_option(argv[0], 'p', optarg, 1, LONG_MAX, &period_ms) != 0) return 2;
            break;
        case 'd':
            if (parse_long_option(argv[0], 'd', optarg, 1, LONG_MAX, &duration_s) != 0) return 2;
            break;
        case 'l':
            if (parse_long_option(argv[0], 'l', optarg, 1, LONG_MAX, &deadline_us) != 0) return 2;
            break;
        case 'r': {
            long parsed;
            if (parse_long_option(argv[0], 'r', optarg, 0, INT_MAX, &parsed) != 0) return 2;
            rt_prio = (int)parsed;
            break;
        }
        case 'o': out = optarg; break;
        case 'H': hbname = optarg; break;
        default:
            fprintf(stderr, "usage: %s [-p ms] [-d s] [-l deadline_us] "
                            "[-r prio] [-o csv] [-H shm_name]\n", argv[0]);
            return 2;
        }
    }
    if (period_ms <= 0 || duration_s <= 0 || deadline_us <= 0) {
        fprintf(stderr, "period, duration and deadline must be positive\n");
        return 2;
    }
    if (rt_prio < 0) {
        fprintf(stderr, "real-time priority must be nonnegative\n");
        return 2;
    }

    if (duration_s > INT64_MAX / 1000 || period_ms > INT64_MAX / 1000000LL ||
        deadline_us > INT64_MAX / 1000LL) {
        fprintf(stderr, "RUN INVALID: timing arguments overflow nanosecond calculations\n");
        return 2;
    }

    uint64_t duration_ms = (uint64_t)duration_s * 1000ULL;
    uint64_t sample_count = duration_ms / (uint64_t)period_ms;
    if (sample_count == 0) {
        fprintf(stderr, "RUN INVALID: duration and period produce zero cycles\n");
        return 2;
    }
    if (sample_count > SIZE_MAX / sizeof(int64_t)) {
        fprintf(stderr, "RUN INVALID: sample count exceeds allocation limits\n");
        return 2;
    }
    size_t n = (size_t)sample_count;

    if (rt_prio > 0 && set_realtime(rt_prio) != 0) return 3;

    struct ub_hb *hb = NULL;
    if (hbname) {
        hb = ub_hb_open(hbname);
        if (!hb) {
            fprintf(stderr, "RUN INVALID: could not initialize guardian heartbeat\n");
            return 1;
        }
        __atomic_store_n(&hb->last_ns, 0, __ATOMIC_RELEASE);
        __atomic_store_n(&hb->count, 0, __ATOMIC_RELAXED);
    }

    int64_t *late = malloc(n * sizeof *late);
    if (!late) {
        perror("malloc");
        fprintf(stderr, "RUN INVALID: could not allocate lateness samples\n");
        return 1;
    }

    const int64_t period_ns = period_ms * 1000000LL;
    struct timespec now, next_ts;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) {
        perror("clock_gettime");
        fprintf(stderr, "RUN INVALID: initial monotonic clock read failed\n");
        free(late);
        return 1;
    }
    int64_t current_ns;
    if (ts_to_ns(&now, &current_ns) != 0) {
        fprintf(stderr, "RUN INVALID: initial monotonic timestamp is out of range\n");
        free(late);
        return 1;
    }
    if (current_ns > INT64_MAX - period_ns) {
        fprintf(stderr, "RUN INVALID: first deadline overflows monotonic timestamp\n");
        free(late);
        return 2;
    }
    int64_t next = current_ns + period_ns;

    for (size_t i = 0; i < n; i++) {
        ns_to_ts(next, &next_ts);
        int rc;
        do {
            rc = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next_ts, NULL);
        } while (rc == EINTR);

        if (rc != 0) {
            errno = rc;
            perror("clock_nanosleep");
            fprintf(stderr, "RUN INVALID: absolute timer sleep failed\n");
            free(late);
            return 1;
        }
        if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) {
            perror("clock_gettime");
            fprintf(stderr, "RUN INVALID: monotonic clock read failed after wake-up\n");
            free(late);
            return 1;
        }
        int64_t wake_ns;
        if (ts_to_ns(&now, &wake_ns) != 0) {
            fprintf(stderr, "RUN INVALID: wake-up timestamp is out of range\n");
            free(late);
            return 1;
        }
        late[i] = wake_ns - next; /* how late we woke up, in ns */
        if (hb) {
            __atomic_store_n(&hb->last_ns, wake_ns, __ATOMIC_RELEASE);
            __atomic_fetch_add(&hb->count, 1, __ATOMIC_RELAXED);
        }
        if (i + 1 < n) {
            if (next > INT64_MAX - period_ns) {
                fprintf(stderr, "RUN INVALID: timer deadline overflow\n");
                free(late);
                return 2;
            }
            next += period_ns;
        }
    }

    if (out) {
        FILE *f = fopen(out, "w");
        if (!f) {
            perror("fopen");
            fprintf(stderr, "RUN INVALID: could not open lateness output\n");
            free(late);
            return 1;
        }
        if (fprintf(f, "cycle,lateness_us\n") < 0) {
            perror("fprintf");
            fclose(f);
            fprintf(stderr, "RUN INVALID: could not write lateness output\n");
            free(late);
            return 1;
        }
        int write_failed = 0;
        for (size_t i = 0; i < n; i++) {
            if (fprintf(f, "%zu,%.3f\n", i, late[i] / 1000.0) < 0) {
                write_failed = 1;
                break;
            }
        }
        int close_failed = fclose(f) != 0;
        if (write_failed || close_failed) {
            perror(write_failed ? "fprintf" : "fclose");
            fprintf(stderr, "RUN INVALID: could not write lateness output\n");
            free(late);
            return 1;
        }
    }

    int64_t *s = malloc(n * sizeof *s);
    if (!s) {
        perror("malloc");
        fprintf(stderr, "RUN INVALID: could not allocate sorted timing samples\n");
        free(late);
        return 1;
    }
    memcpy(s, late, n * sizeof *s);
    qsort(s, n, sizeof *s, cmp_i64);

    size_t misses = 0;
    double sum = 0;
    for (size_t i = 0; i < n; i++) {
        if (late[i] > deadline_us * 1000LL) misses++;
        sum += (double)late[i];
    }

    printf("cycles=%zu period=%ldms deadline=%ldus\n", n, period_ms, deadline_us);
    printf("lateness_us: mean=%.1f p50=%.1f p99=%.1f p99.99=%.1f max=%.1f\n",
           sum / (double)n / 1000.0,
           pct(s, n, 50) / 1000.0, pct(s, n, 99) / 1000.0,
           pct(s, n, 99.99) / 1000.0, s[n - 1] / 1000.0);
    printf("deadline_misses=%zu (%.3f%%)\n", misses, 100.0 * (double)misses / (double)n);

    free(s);
    free(late);
    return 0;
}
