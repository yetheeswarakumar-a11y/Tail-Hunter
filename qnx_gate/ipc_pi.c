/* ipc_pi.c - QNX message passing, priority inheritance on vs off.
 * Server (prio 10) and client (prio 50) are separate processes.
 * Usage: ipc_pi -m inherit|fixed [-d secs] [-p period_ms] [-o rtt.csv] */
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/neutrino.h>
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

static void set_prio(int prio)
{
    struct sched_param sp;
    memset(&sp, 0, sizeof sp);
    sp.sched_priority = prio;
    int rc = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
    if (rc != 0) { fprintf(stderr, "priority %d failed: %s\n", prio, strerror(rc)); exit(3); }
}

static int client(int chid, pid_t server, long secs, long period_ms, const char *out)
{
    set_prio(50);
    int coid = ConnectAttach(0, server, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1) { perror("ConnectAttach"); return 1; }
    long cap = secs * 1000 / period_ms + 10, n = 0, over = 0;
    double *rtt = malloc(cap * sizeof *rtt), max = 0;
    if (!rtt) { perror("malloc"); return 1; }
    int64_t period = period_ms * 1000000LL;
    int64_t end_base = now_ns();
    if (end_base < 0 || secs > (INT64_MAX - end_base) / 1000000000LL) {
        fprintf(stderr, "duration is too large for the monotonic timer\n");
        free(rtt);
        return 1;
    }
    int64_t next_base = now_ns();
    if (next_base < 0 || next_base > INT64_MAX - period) {
        fprintf(stderr, "period is too large for the monotonic timer\n");
        free(rtt);
        return 1;
    }
    int64_t next = next_base + period;
    int64_t end = end_base + secs * 1000000000LL;
    while (now_ns() < end && n < cap) {
        struct timespec ts = { next / 1000000000LL, next % 1000000000LL };
        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL) == EINTR) {}
        int msg = (int)n, reply = 0;
        int64_t t0 = now_ns();
        if (MsgSend(coid, &msg, sizeof msg, &reply, sizeof reply) == -1) { perror("MsgSend"); return 1; }
        int64_t t1 = now_ns();
        rtt[n] = (t1 - t0) / 1000.0;
        if (rtt[n] > max) max = rtt[n];
        if (rtt[n] > 100000.0) over++;
        n++;
        next += period;
        if (next < t1) next = t1 + period;
    }
    FILE *f = out ? fopen(out, "w") : NULL;
    if (f) {
        fprintf(f, "request,rtt_us\n");
        for (long i = 0; i < n; i++) fprintf(f, "%ld,%.3f\n", i, rtt[i]);
        fclose(f);
    }
    printf("requests=%ld max_rtt_us=%.1f over100ms=%ld\n", n, max, over);
    return 0;
}

int main(int argc, char **argv)
{
    const char *mode = "inherit", *out = NULL;
    long secs = 12, period_ms = 10;
    int opt;
    while ((opt = getopt(argc, argv, "m:d:p:o:")) != -1) {
        if (opt == 'm') mode = optarg;
        else if (opt == 'd') {
            if (parse_long_option(argv[0], 'd', optarg, 1, LONG_MAX, &secs) != 0) return 2;
        } else if (opt == 'p') {
            if (parse_long_option(argv[0], 'p', optarg, 1, LONG_MAX, &period_ms) != 0) return 2;
        } else if (opt == 'o') out = optarg;
        else return 2;
    }
    if ((strcmp(mode, "inherit") && strcmp(mode, "fixed")) ||
        secs > (LONG_MAX - 10) / 1000 ||
        secs > INT64_MAX / 1000000000LL ||
        period_ms > INT64_MAX / 1000000LL) {
        fprintf(stderr, "usage: %s -m inherit|fixed [-d secs] [-p ms] [-o csv]\n", argv[0]);
        fprintf(stderr, "%s: duration or period is outside the safe range\n", argv[0]);
        return 2;
    }
    long max_requests = secs * 1000 / period_ms + 10;
    if ((uintmax_t)max_requests > (uintmax_t)SIZE_MAX / sizeof(double)) {
        fprintf(stderr, "%s: request sample allocation would be too large\n", argv[0]);
        return 2;
    }
    unsigned flags = _NTO_CHF_DISCONNECT;
    if (strcmp(mode, "fixed") == 0) flags |= _NTO_CHF_FIXED_PRIORITY;
    int chid = ChannelCreate(flags);
    if (chid == -1) { perror("ChannelCreate"); return 1; }
    set_prio(10);
    printf("mode=%s server_prio=10 client_prio=50\n", mode);
    fflush(stdout);
    pid_t server = getpid(), kid = fork();
    if (kid == -1) { perror("fork"); return 1; }
    if (kid == 0) exit(client(chid, server, secs, period_ms, out));

    union { struct _pulse pulse; int num; } in;
    for (;;) {
        int rcvid = MsgReceive(chid, &in, sizeof in, NULL);
        if (rcvid == -1) { perror("MsgReceive"); break; }
        if (rcvid == 0) {
            if (in.pulse.code == _PULSE_CODE_DISCONNECT) { ConnectDetach(in.pulse.scoid); break; }
            continue;
        }
        volatile unsigned long x = 0;
        for (int k = 0; k < 20000; k++) x += k;
        int reply = in.num;
        MsgReply(rcvid, EOK, &reply, sizeof reply);
    }
    int st = 0;
    waitpid(kid, &st, 0);
    ChannelDestroy(chid);
    return WIFEXITED(st) ? WEXITSTATUS(st) : 1;
}
