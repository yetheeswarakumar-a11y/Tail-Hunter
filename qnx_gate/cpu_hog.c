#define _POSIX_C_SOURCE 200809L
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    int nproc = 4, opt;
    long duration_s = 10;

    while ((opt = getopt(argc, argv, "n:d:")) != -1) {
        switch (opt) {
        case 'n': nproc = atoi(optarg); break;
        case 'd': duration_s = atol(optarg); break;
        default:
            fprintf(stderr, "usage: %s [-n processes] [-d duration_s]\n", argv[0]);
            return 2;
        }
    }
    if (nproc <= 0 || duration_s <= 0) {
        fprintf(stderr, "processes and duration must be positive\n");
        return 2;
    }

    for (int i = 0; i < nproc; i++) {
        pid_t pid = fork();
        if (pid < 0) { perror("fork"); return 1; }
        if (pid == 0) {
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
