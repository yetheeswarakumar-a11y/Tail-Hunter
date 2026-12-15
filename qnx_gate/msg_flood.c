/* Portable stand-in: floods a pipe with messages. A QNX-native MsgSend
 * version is a later step. rate=0 means as fast as possible. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "parse_args.h"

static int64_t now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000000000LL + t.tv_nsec;
}

int main(int argc, char **argv)
{
    long rate = 10000, duration_s = 10, size = 64;
    int opt;
    while ((opt = getopt(argc, argv, "r:d:z:")) != -1) {
        switch (opt) {
        case 'r':
            if (parse_long_option(argv[0], 'r', optarg, 0, LONG_MAX, &rate) != 0) return 2;
            break;
        case 'd':
            if (parse_long_option(argv[0], 'd', optarg, 1, INT64_MAX / 1000000000LL, &duration_s) != 0)
                return 2;
            break;
        case 'z':
            if (parse_long_option(argv[0], 'z', optarg, 1, 4096, &size) != 0) return 2;
            break;
        default:
            fprintf(stderr, "usage: %s [-r msgs_per_s] [-d duration_s] [-z bytes]\n", argv[0]);
            return 2;
        }
    }
    signal(SIGPIPE, SIG_IGN);

    int fd[2];
    if (pipe(fd) != 0) { perror("pipe"); return 1; }
    pid_t pid = fork();
    if (pid < 0) { perror("fork"); return 1; }
    if (pid == 0) {
        char buf[4096];
        close(fd[1]);
        while (read(fd[0], buf, sizeof buf) > 0) {}
        _exit(0);
    }
    close(fd[0]);

    char msg[4096];
    memset(msg, 'x', sizeof msg);
    int64_t start = now_ns();
    if (start < 0 || duration_s > (INT64_MAX - start) / 1000000000LL) {
        fprintf(stderr, "%s: duration is too large for the monotonic timer\n", argv[0]);
        close(fd[1]);
        int status;
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
        return 2;
    }
    int64_t end = start + duration_s * 1000000000LL;
    int64_t gap = rate > 0 ? 1000000000LL / rate : 0, next = start;
    unsigned long sent = 0;

    for (;;) {
        int64_t t = now_ns();
        if (t >= end) break;
        if (rate > 0 && t < next) continue;
        if (write(fd[1], msg, (size_t)size) < 0 && errno != EINTR) break;
        sent++;
        next += gap;
    }
    close(fd[1]);
    waitpid(pid, NULL, 0);
    double secs = (double)(now_ns() - start) / 1e9;
    printf("msg_flood: sent=%lu in %.2fs (%.0f msgs/s, requested %ld)\n",
           sent, secs, (double)sent / secs, rate);
    return 0;
}
