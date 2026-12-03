#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    long pid = 0, delay_ms = 1000;
    int sig = SIGKILL, opt;
    while ((opt = getopt(argc, argv, "p:t:s:")) != -1) {
        switch (opt) {
        case 'p': pid = atol(optarg); break;
        case 't': delay_ms = atol(optarg); break;
        case 's': sig = atoi(optarg); break;
        default:
            fprintf(stderr, "usage: %s -p pid [-t delay_ms] [-s signal]\n", argv[0]);
            return 2;
        }
    }
    if (pid <= 0 || delay_ms < 0) {
        fprintf(stderr, "need -p pid (>0) and -t delay_ms (>=0)\n");
        return 2;
    }
    struct timespec ts = { delay_ms / 1000, (delay_ms % 1000) * 1000000L };
    while (nanosleep(&ts, &ts) == -1 && errno == EINTR) {}

    if (kill((pid_t)pid, sig) != 0) { perror("kill"); return 1; }
    printf("crash_after: sent signal %d to pid %ld after %ld ms\n", sig, pid, delay_ms);
    return 0;
}
