/* sporadic_hog.c - CPU hogs under a kernel-enforced budget (QNX SCHED_SPORADIC).
 * Usage: sporadic_hog [-n procs] [-d secs] [-p prio] [-L low_prio] [-b budget_ms] [-T period_ms] */
#ifndef _QNX_SOURCE
#define _QNX_SOURCE
#endif
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "parse_args.h"

static int64_t now_ns(void);

static int sleep_ms(long ms)
{
    struct timespec delay = {ms / 1000, (ms % 1000) * 1000000L};
    int rc;
    do {
        rc = clock_nanosleep(CLOCK_MONOTONIC, 0, &delay, &delay);
    } while (rc == EINTR);
    if (rc != 0) {
        errno = rc;
        return -1;
    }
    return 0;
}

static int reap_child(pid_t *pid, int *status, int64_t deadline_ns)
{
    for (;;) {
        pid_t result;
        do {
            result = waitpid(*pid, status, WNOHANG);
        } while (result < 0 && errno == EINTR);
        if (result == *pid) {
            *pid = 0;
            return 0;
        }
        if (result < 0) {
            if (errno == ECHILD) *pid = 0;
            return -1;
        }
        int64_t now = now_ns();
        if (now < 0) return -1;
        if (now >= deadline_ns) {
            errno = ETIMEDOUT;
            return -1;
        }
        if (sleep_ms(1) != 0) return -1;
    }
}

static int stop_children(pid_t *pids, size_t count)
{
    int failed = 0;
    for (size_t i = 0; i < count; i++) {
        if (pids[i] != 0 && kill(pids[i], SIGKILL) != 0 && errno != ESRCH) {
            fprintf(stderr, "kill child %ld failed: %s\n", (long)pids[i], strerror(errno));
            failed = 1;
        }
    }
    for (int k = 0; k < 200; k++) {
        size_t remaining = 0;
        for (size_t i = 0; i < count; i++) {
            if (pids[i] == 0) continue;
            int status;
            pid_t result;
            do {
                result = waitpid(pids[i], &status, WNOHANG);
            } while (result < 0 && errno == EINTR);
            if (result == pids[i]) {
                pids[i] = 0;
            } else if (result == 0) {
                remaining++;
            } else {
                fprintf(stderr, "waitpid child %ld failed: %s\n", (long)pids[i], strerror(errno));
                pids[i] = 0;
                failed = 1;
            }
        }
        if (remaining == 0) return failed ? -1 : 0;
        if (sleep_ms(1) != 0) {
            fprintf(stderr, "child cleanup wait failed: %s\n", strerror(errno));
            return -1;
        }
    }
    for (size_t i = 0; i < count; i++) {
        if (pids[i] != 0) {
            fprintf(stderr, "child %ld did not terminate within cleanup timeout\n", (long)pids[i]);
            failed = 1;
        }
    }
    return failed ? -1 : 0;
}

static int64_t now_ns(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) != 0) return -1;
    if (t.tv_sec < 0 || t.tv_nsec < 0 || t.tv_nsec >= 1000000000L ||
        (uint64_t)t.tv_sec > ((uint64_t)INT64_MAX - (uint64_t)t.tv_nsec) / 1000000000ULL) {
        errno = EOVERFLOW;
        return -1;
    }
    return (int64_t)t.tv_sec * 1000000000LL + t.tv_nsec;
}

int main(int argc, char **argv)
{
    long n = 4, d = 4, prio = 60, low = 5, budget = 3, period = 10;
    int opt;
    while ((opt = getopt(argc, argv, "n:d:p:L:b:T:")) != -1) {
        if (opt == 'n') {
            if (parse_long_option(argv[0], opt, optarg, 1, LONG_MAX, &n) != 0) return 2;
        } else if (opt == 'd') {
            if (parse_long_option(argv[0], opt, optarg, 1, LONG_MAX, &d) != 0) return 2;
        } else if (opt == 'p') {
            if (parse_long_option(argv[0], opt, optarg, 1, INT_MAX, &prio) != 0) return 2;
        } else if (opt == 'L') {
            if (parse_long_option(argv[0], opt, optarg, 1, INT_MAX, &low) != 0) return 2;
        } else if (opt == 'b') {
            if (parse_long_option(argv[0], opt, optarg, 1, 998, &budget) != 0) return 2;
        } else if (opt == 'T') {
            if (parse_long_option(argv[0], opt, optarg, 1, 999, &period) != 0) return 2;
        } else return 2;
    }
    if (n <= 0 || d <= 0 || low <= 0 || prio <= low || budget <= 0 || period <= budget || period >= 1000) {
        fprintf(stderr, "bad arguments (need prio > low, budget < period < 1000 ms)\n");
        return 2;
    }
    int64_t start = now_ns();
    if (start < 0) { perror("clock_gettime"); return 1; }
    if (d > INT64_MAX / 1000000000LL ||
        start > INT64_MAX - d * 1000000000LL) {
        fprintf(stderr, "duration is too large\n");
        return 2;
    }
    int64_t end = start + d * 1000000000LL;
    if ((uint64_t)n > (uint64_t)SIZE_MAX / sizeof(pid_t)) {
        fprintf(stderr, "process count is too large\n");
        return 2;
    }
    pid_t *pids = calloc((size_t)n, sizeof *pids);
    if (!pids) { perror("calloc"); return 1; }
    size_t started = 0;
    for (long i = 0; i < n; i++) {
        pid_t pid = fork();
        if (pid < 0) {
            perror("fork");
            (void)stop_children(pids, started);
            free(pids);
            return 1;
        }
        if (pid == 0) {
            struct sched_param sp;
            memset(&sp, 0, sizeof sp);
            sp.sched_priority = prio;
            sp.sched_ss_low_priority = low;
            sp.sched_ss_max_repl = 1;
            sp.sched_ss_init_budget.tv_nsec = budget * 1000000L;
            sp.sched_ss_repl_period.tv_nsec = period * 1000000L;
            int rc = pthread_setschedparam(pthread_self(), SCHED_SPORADIC, &sp);
            if (rc != 0) { fprintf(stderr, "SCHED_SPORADIC failed: %s\n", strerror(rc)); _exit(1); }
            volatile unsigned long x = 0;
            for (;;) {
                int64_t now = now_ns();
                if (now < 0) {
                    perror("clock_gettime");
                    _exit(1);
                }
                if (now >= end) break;
                for (int k = 0; k < 100000; k++) x += k;
            }
            _exit(0);
        }
        pids[started++] = pid;
    }
    int bad = 0;
    int64_t wait_deadline = end > INT64_MAX - 5000000000LL
        ? INT64_MAX : end + 5000000000LL;
    for (size_t i = 0; i < started; i++) {
        int st;
        pid_t child = pids[i];
        if (reap_child(&pids[i], &st, wait_deadline) != 0) {
            fprintf(stderr, "waitpid child %ld failed: %s\n", (long)child, strerror(errno));
            bad = 1;
            (void)stop_children(pids, started);
            break;
        } else if (!WIFEXITED(st) || WEXITSTATUS(st)) {
            bad = 1;
        }
    }
    free(pids);
    printf("sporadic_hog: n=%ld budget=%ldms period=%ldms %s\n", n, budget, period, bad ? "FAILED" : "ok");
    return bad;
}
