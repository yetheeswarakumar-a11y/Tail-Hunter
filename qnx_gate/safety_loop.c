/* safety_loop.c - critical path: wakes every PERIOD ms, records wake-up lateness.
 * With -H it also writes a heartbeat to shared memory for the guardian.
 * Usage: safety_loop [-p ms] [-d s] [-l deadline_us] [-r prio] [-o csv] [-H shm_name] */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "hb.h"

#define NS_PER_SEC 1000000000LL

static int64_t ts_to_ns(const struct timespec *t)
{
    return (int64_t)t->tv_sec * NS_PER_SEC + t->tv_nsec;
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

/* Try to run this thread with real-time FIFO scheduling. Not fatal if it fails. */
static void set_realtime(int prio)
{
    struct sched_param sp;
    memset(&sp, 0, sizeof sp);
    sp.sched_priority = prio;
    int rc = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
    if (rc != 0)
        fprintf(stderr, "warning: SCHED_FIFO prio %d not applied (%s); "
                        "running with default scheduling\n", prio, strerror(rc));
    else
        fprintf(stderr, "running with SCHED_FIFO priority %d\n", prio);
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
        case 'p': period_ms = atol(optarg); break;
        case 'd': duration_s = atol(optarg); break;
        case 'l': deadline_us = atol(optarg); break;
        case 'r': rt_prio = atoi(optarg); break;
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

    if (rt_prio > 0) set_realtime(rt_prio);

    struct ub_hb *hb = NULL;
    if (hbname) {
        hb = ub_hb_open(hbname);
        if (!hb) return 1;
        __atomic_store_n(&hb->last_ns, 0, __ATOMIC_RELEASE);
        __atomic_store_n(&hb->count, 0, __ATOMIC_RELAXED);
    }

    size_t n = (size_t)((duration_s * 1000) / period_ms);
    int64_t *late = malloc(n * sizeof *late);
    if (!late) { perror("malloc"); return 1; }

    const int64_t period_ns = period_ms * 1000000LL;
    struct timespec now, next_ts;
    clock_gettime(CLOCK_MONOTONIC, &now);
    int64_t next = ts_to_ns(&now) + period_ns;

    for (size_t i = 0; i < n; i++) {
        ns_to_ts(next, &next_ts);
        int rc;
        do {
            rc = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next_ts, NULL);
        } while (rc == EINTR);

        clock_gettime(CLOCK_MONOTONIC, &now);
        late[i] = ts_to_ns(&now) - next; /* how late we woke up, in ns */
        if (hb) {
            __atomic_store_n(&hb->last_ns, ts_to_ns(&now), __ATOMIC_RELEASE);
            __atomic_fetch_add(&hb->count, 1, __ATOMIC_RELAXED);
        }
        next += period_ns;
    }

    if (out) {
        FILE *f = fopen(out, "w");
        if (!f) { perror("fopen"); } else {
            fprintf(f, "cycle,lateness_us\n");
            for (size_t i = 0; i < n; i++)
                fprintf(f, "%zu,%.3f\n", i, late[i] / 1000.0);
            fclose(f);
        }
    }

    int64_t *s = malloc(n * sizeof *s);
    if (!s) { perror("malloc"); return 1; }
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
