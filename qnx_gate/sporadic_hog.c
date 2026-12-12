/* sporadic_hog.c - CPU hogs under a kernel-enforced budget (QNX SCHED_SPORADIC).
 * Usage: sporadic_hog [-n procs] [-d secs] [-p prio] [-L low_prio] [-b budget_ms] [-T period_ms] */
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int64_t now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000000000LL + t.tv_nsec;
}

int main(int argc, char **argv)
{
    long n = 4, d = 4, prio = 60, low = 5, budget = 3, period = 10;
    int opt;
    while ((opt = getopt(argc, argv, "n:d:p:L:b:T:")) != -1) {
        if (opt == 'n') n = atol(optarg);
        else if (opt == 'd') d = atol(optarg);
        else if (opt == 'p') prio = atol(optarg);
        else if (opt == 'L') low = atol(optarg);
        else if (opt == 'b') budget = atol(optarg);
        else if (opt == 'T') period = atol(optarg);
        else return 2;
    }
    if (n <= 0 || d <= 0 || low <= 0 || prio <= low || budget <= 0 || period <= budget || period >= 1000) {
        fprintf(stderr, "bad arguments (need prio > low, budget < period < 1000 ms)\n");
        return 2;
    }
    int64_t end = now_ns() + d * 1000000000LL;
    for (long i = 0; i < n; i++) {
        pid_t pid = fork();
        if (pid < 0) { perror("fork"); return 1; }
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
            while (now_ns() < end)
                for (int k = 0; k < 100000; k++) x += k;
            _exit(0);
        }
    }
    int bad = 0, st;
    while (wait(&st) > 0)
        if (!WIFEXITED(st) || WEXITSTATUS(st)) bad = 1;
    printf("sporadic_hog: n=%ld budget=%ldms period=%ldms %s\n", n, budget, period, bad ? "FAILED" : "ok");
    return bad;
}
