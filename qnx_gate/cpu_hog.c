#define _POSIX_C_SOURCE 200809L
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    int nproc = 4, prio = 0, opt;
    long duration_s = 10;

    while ((opt = getopt(argc, argv, "n:d:p:")) != -1) {
        switch (opt) {
        case 'n': nproc = atoi(optarg); break;
        case 'd': duration_s = atol(optarg); break;
        case 'p': prio = atoi(optarg); break;
        default:
            fprintf(stderr, "usage: %s [-n processes] [-d duration_s] [-p sched_priority]\n", argv[0]);
            return 2;
        }
    }
    if (nproc <= 0 || duration_s <= 0 || prio < 0) {
        fprintf(stderr, "processes and duration must be positive, priority >= 0\n");
        return 2;
    }

    for (int i = 0; i < nproc; i++) {
        pid_t pid = fork();
        if (pid < 0) { perror("fork"); return 1; }
        if (pid == 0) {
            if (prio > 0) {
                struct sched_param sp;
                memset(&sp, 0, sizeof sp);
                sp.sched_priority = prio;
                int rc = pthread_setschedparam(pthread_self(), SCHED_RR, &sp);
                if (rc != 0)
                    fprintf(stderr, "warning: hog priority %d not applied (%s)\n", prio, strerror(rc));
            }
            struct timespec t;
            clock_gettime(CLOCK_MONOTONIC, &t);
            time_t end = t.tv_sec + duration_s;
            volatile unsigned long x = 0;
            for (;;) {
                for (int k = 0; k < 1000000; k++) x += (unsigned long)k;
                clock_gettime(CLOCK_MONOTONIC, &t);
                if (t.tv_sec >= end) break;
            }
            _exit(0);
        }
    }
    for (int i = 0; i < nproc; i++) wait(NULL);
    return 0;
}
