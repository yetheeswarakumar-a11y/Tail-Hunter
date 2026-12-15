#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

#include "parse_args.h"

int main(int argc, char **argv)
{
    long pid = 0, delay_ms = 1000;
    int sig = SIGKILL, opt;
    while ((opt = getopt(argc, argv, "p:t:s:")) != -1) {
        switch (opt) {
        case 'p':
            if (parse_long_option(argv[0], 'p', optarg, 1, LONG_MAX, &pid) != 0) return 2;
            break;
        case 't':
            if (parse_long_option(argv[0], 't', optarg, 0, LONG_MAX, &delay_ms) != 0) return 2;
            break;
        case 's': {
            long parsed;
            if (parse_long_option(argv[0], 's', optarg, 1, INT_MAX, &parsed) != 0) return 2;
            sig = (int)parsed;
            break;
        }
        default:
            fprintf(stderr, "usage: %s -p pid [-t delay_ms] [-s signal]\n", argv[0]);
            return 2;
        }
    }
    pid_t target_pid = (pid_t)pid;
    long delay_seconds = delay_ms / 1000;
    time_t delay_time = (time_t)delay_seconds;
    if (pid <= 0) {
        fprintf(stderr, "usage: %s -p pid (>0) [-t delay_ms >=0] [-s signal]\n", argv[0]);
        return 2;
    }
    if ((long)target_pid != pid || (long)delay_time != delay_seconds) {
        fprintf(stderr, "%s: pid or delay is outside the platform range\n", argv[0]);
        return 2;
    }
    struct timespec ts = { delay_time, (delay_ms % 1000) * 1000000L };
    while (nanosleep(&ts, &ts) == -1 && errno == EINTR) {}

    if (kill(target_pid, sig) != 0) { perror("kill"); return 1; }
    printf("crash_after: sent signal %d to pid %ld after %ld ms\n", sig, pid, delay_ms);
    return 0;
}
