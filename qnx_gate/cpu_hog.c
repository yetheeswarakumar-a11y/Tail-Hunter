#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <stdint.h>
#include <unistd.h>

#include "parse_args.h"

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

static int stop_children(pid_t *pids, int count)
{
    int failed = 0;
    for (int i = 0; i < count; i++) {
        if (pids[i] != 0 && kill(pids[i], SIGKILL) != 0 && errno != ESRCH) {
            fprintf(stderr, "kill child %ld failed: %s\n", (long)pids[i], strerror(errno));
            failed = 1;
        }
    }
    for (int k = 0; k < 200; k++) {
        int remaining = 0;
        for (int i = 0; i < count; i++) {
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
    for (int i = 0; i < count; i++) {
        if (pids[i] != 0) {
            fprintf(stderr, "child %ld did not terminate within cleanup timeout\n", (long)pids[i]);
            failed = 1;
        }
    }
    return failed ? -1 : 0;
}

int main(int argc, char **argv)
{
    int nproc = 4, prio = 0, opt;
    long duration_s = 10;

    while ((opt = getopt(argc, argv, "n:d:p:")) != -1) {
        switch (opt) {
        case 'n': {
            long parsed;
            if (parse_long_option(argv[0], 'n', optarg, 1, INT_MAX, &parsed) != 0) return 2;
            nproc = (int)parsed;
            break;
        }
        case 'd':
            if (parse_long_option(argv[0], 'd', optarg, 1, LONG_MAX, &duration_s) != 0) return 2;
            break;
        case 'p': {
            long parsed;
            if (parse_long_option(argv[0], 'p', optarg, 0, INT_MAX, &parsed) != 0) return 2;
            prio = (int)parsed;
            break;
        }
        default:
            fprintf(stderr, "usage: %s [-n processes] [-d duration_s] [-p sched_priority]\n", argv[0]);
            return 2;
        }
    }
    if (nproc <= 0 || duration_s <= 0 || prio < 0) {
        fprintf(stderr, "processes and duration must be positive, priority >= 0\n");
        return 2;
    }

    int64_t start_ns = now_ns();
    if (start_ns < 0) {
        perror("clock_gettime");
        return 1;
    }
    if (duration_s > (INT64_MAX - start_ns) / 1000000000LL) {
        fprintf(stderr, "duration is too large\n");
        return 2;
    }
    int64_t end_ns = start_ns + duration_s * 1000000000LL;

    if ((size_t)nproc > SIZE_MAX / sizeof(pid_t)) {
        fprintf(stderr, "process count is too large\n");
        return 2;
    }
    pid_t *pids = calloc((size_t)nproc, sizeof *pids);
    if (!pids) { perror("calloc"); return 1; }
    int started = 0;
    for (int i = 0; i < nproc; i++) {
        pid_t pid = fork();
        if (pid < 0) {
            perror("fork");
            (void)stop_children(pids, started);
            free(pids);
            return 1;
        }
        if (pid == 0) {
            if (prio > 0) {
                struct sched_param sp;
                memset(&sp, 0, sizeof sp);
                sp.sched_priority = prio;
                int rc = pthread_setschedparam(pthread_self(), SCHED_RR, &sp);
                if (rc != 0)
                    fprintf(stderr, "warning: hog priority %d not applied (%s)\n", prio, strerror(rc));
            }
            volatile unsigned long x = 0;
            for (;;) {
                int64_t current = now_ns();
                if (current < 0) {
                    perror("clock_gettime");
                    _exit(1);
                }
                if (current >= end_ns) break;
                for (int k = 0; k < 100000; k++) x += (unsigned long)k;
            }
            _exit(0);
        }
        pids[started++] = pid;
    }
    int failed = 0;
    int64_t wait_deadline = end_ns > INT64_MAX - 5000000000LL
        ? INT64_MAX : end_ns + 5000000000LL;
    for (int i = 0; i < started; i++) {
        int status;
        pid_t child = pids[i];
        if (reap_child(&pids[i], &status, wait_deadline) != 0) {
            fprintf(stderr, "waitpid child %ld failed: %s\n", (long)child, strerror(errno));
            failed = 1;
            (void)stop_children(pids, started);
            break;
        } else if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
            failed = 1;
        }
    }
    free(pids);
    return failed ? 1 : 0;
}
