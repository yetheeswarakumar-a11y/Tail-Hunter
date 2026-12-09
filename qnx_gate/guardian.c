/* guardian.c - watchdog supervisor. Watches the safety loop's shared-memory heartbeat.
 * If it stalls longer than -t ms, kills every managed service (process group), waits for
 * the heartbeat to resume, and restarts services with exponential backoff (circuit breaker
 * after -M restarts). Run it at a priority ABOVE every service it manages (-r).
 * QNX behavior of shm, process groups and priorities is UNVERIFIED.
 * Usage: guardian -d secs [-n shm] [-t stall_ms] [-i poll_ms] [-w warmup_s] [-r prio]
 *                 [-S service_prio] [-B backoff_ms] [-M max_restarts] [-o out.json] -x "cmd" ... */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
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

#include "hb.h"

#define MAX_SVC 8
#define MAX_STALLS 64

struct svc { const char *cmd; pid_t pgid; int running; };
struct stall { int64_t start, detected, killed, resumed; };

static int64_t now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000000000LL + t.tv_nsec;
}

static void sleep_ms(long ms)
{
    struct timespec ts = { ms / 1000, (ms % 1000) * 1000000L };
    while (clock_nanosleep(CLOCK_MONOTONIC, 0, &ts, &ts) == EINTR) {}
}

static void reset_sched(int prio)
{
    struct sched_param sp;
    memset(&sp, 0, sizeof sp);
#ifdef __QNXNTO__
    sp.sched_priority = prio > 0 ? prio : 10;
    pthread_setschedparam(pthread_self(), SCHED_RR, &sp);
#else
    (void)prio;
    sched_setscheduler(0, SCHED_OTHER, &sp);
#endif
}

static int start_service(struct svc *s, int svc_prio)
{
    pid_t pid = fork();
    if (pid < 0) { perror("fork"); return -1; }
    if (pid == 0) {
        setpgid(0, 0);
        reset_sched(svc_prio);
        execl("/bin/sh", "sh", "-c", s->cmd, (char *)NULL);
        _exit(127);
    }
    setpgid(pid, pid);
    s->pgid = pid;
    s->running = 1;
    return 0;
}

static void kill_all(struct svc *sv, int n)
{
    for (int i = 0; i < n; i++)
        if (sv[i].running) { kill(-sv[i].pgid, SIGKILL); sv[i].running = 0; }
}

int main(int argc, char **argv)
{
    const char *shm = "/ub_hb", *outp = NULL;
    long stall_ms = 50, poll_ms = 5, warmup_s = 0, duration_s = 0, backoff_ms = 1000;
    int gprio = 0, sprio = 0, max_restarts = 3, nsvc = 0, opt;
    struct svc sv[MAX_SVC];

    while ((opt = getopt(argc, argv, "n:t:i:w:d:r:S:B:M:o:x:")) != -1) {
        switch (opt) {
        case 'n': shm = optarg; break;
        case 't': stall_ms = atol(optarg); break;
        case 'i': poll_ms = atol(optarg); break;
        case 'w': warmup_s = atol(optarg); break;
        case 'd': duration_s = atol(optarg); break;
        case 'r': gprio = atoi(optarg); break;
        case 'S': sprio = atoi(optarg); break;
        case 'B': backoff_ms = atol(optarg); break;
        case 'M': max_restarts = atoi(optarg); break;
        case 'o': outp = optarg; break;
        case 'x':
            if (nsvc >= MAX_SVC) { fprintf(stderr, "too many -x services\n"); return 2; }
            sv[nsvc].cmd = optarg; sv[nsvc].pgid = 0; sv[nsvc].running = 0; nsvc++;
            break;
        default:
            fprintf(stderr, "usage: %s -d duration_s [-n shm] [-t stall_ms] [-i poll_ms] [-w warmup_s] "
                            "[-r prio] [-S service_prio] [-B backoff_ms] [-M max_restarts] "
                            "[-o out.json] -x cmd ...\n", argv[0]);
            return 2;
        }
    }
    if (duration_s <= 0 || stall_ms <= 0 || poll_ms <= 0 || nsvc == 0) {
        fprintf(stderr, "need -d > 0, -t > 0, -i > 0 and at least one -x service\n");
        return 2;
    }

    if (gprio > 0) {
        struct sched_param sp;
        memset(&sp, 0, sizeof sp);
        sp.sched_priority = gprio;
        int rc = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
        if (rc != 0) {
            fprintf(stderr, "ERROR: guardian priority %d not applied (%s); run is invalid\n", gprio, strerror(rc));
            return 3;
        }
    }

    struct ub_hb *hb = ub_hb_open(shm);
    if (!hb) return 1;

    /* Wait until the safety loop is really alive: count must increase while we watch. */
    int64_t wait_end = now_ns() + 10LL * 1000000000LL;
    uint64_t c0 = __atomic_load_n(&hb->count, __ATOMIC_RELAXED);
    for (;;) {
        sleep_ms(poll_ms);
        uint64_t c1 = __atomic_load_n(&hb->count, __ATOMIC_RELAXED);
        if (c1 > c0 + 1 && __atomic_load_n(&hb->last_ns, __ATOMIC_ACQUIRE) != 0) break;
        if (now_ns() > wait_end) { fprintf(stderr, "ERROR: no heartbeat from safety loop within 10 s\n"); return 4; }
    }

    const int64_t t0 = now_ns();
    const int64_t stall_ns = stall_ms * 1000000LL;
    struct stall st[MAX_STALLS];
    int nst = 0, started = 0, restarts = 0, recovering = 0;
    int64_t rec_hb = 0, restart_due = 0;
    long cur_backoff = backoff_ms;

    for (;;) {
        int64_t now = now_ns();
        while (waitpid(-1, NULL, WNOHANG) > 0) {}
        if (!started && now - t0 >= warmup_s * 1000000000LL) {
            for (int i = 0; i < nsvc; i++) start_service(&sv[i], sprio);
            started = 1;
        }
        if (now - t0 >= duration_s * 1000000000LL) break;

        int64_t last = __atomic_load_n(&hb->last_ns, __ATOMIC_ACQUIRE);
        if (!recovering) {
            if (last != 0 && now - last > stall_ns && nst < MAX_STALLS) {
                kill_all(sv, nsvc);
                st[nst].start = last; st[nst].detected = now; st[nst].killed = now_ns(); st[nst].resumed = -1;
                rec_hb = last; recovering = 1;
                if (restarts < max_restarts) restart_due = now + cur_backoff * 1000000LL;
                nst++;
            }
        } else if (last > rec_hb) {
            st[nst - 1].resumed = last;
            recovering = 0;
        }
        if (!recovering && restart_due && now >= restart_due) {
            for (int i = 0; i < nsvc; i++) start_service(&sv[i], sprio);
            restarts++;
            cur_backoff *= 2;
            restart_due = 0;
        }
        sleep_ms(poll_ms);
    }

    kill_all(sv, nsvc);
    for (int k = 0; k < 200; k++) {   /* wait up to ~200 ms for killed services to be reaped */
        pid_t r = waitpid(-1, NULL, WNOHANG);
        if (r < 0 && errno == ECHILD) break;
        if (r == 0) sleep_ms(1);
    }
    shm_unlink(shm);

    int circuit_open = (nst > 0 && restarts >= max_restarts);
    FILE *f = outp ? fopen(outp, "w") : stdout;
    if (!f) { perror("fopen"); f = stdout; }
    fprintf(f, "{\"stalls\":[");
    for (int i = 0; i < nst; i++) {
        double a = (st[i].start - t0) / 1e6, b = (st[i].detected - t0) / 1e6, c = (st[i].killed - t0) / 1e6;
        double r = st[i].resumed < 0 ? -1.0 : (st[i].resumed - t0) / 1e6;
        double down = st[i].resumed < 0 ? -1.0 : (st[i].resumed - st[i].start) / 1e6;
        fprintf(f, "%s{\"stall_start_ms\":%.1f,\"detected_ms\":%.1f,\"killed_ms\":%.1f,"
                   "\"resumed_ms\":%.1f,\"down_ms\":%.1f}", i ? "," : "", a, b, c, r, down);
    }
    fprintf(f, "],\"restarts\":%d,\"circuit_open\":%s,\"stall_threshold_ms\":%ld,\"duration_ms\":%.1f}\n",
            restarts, circuit_open ? "true" : "false", stall_ms, (now_ns() - t0) / 1e6);
    if (f != stdout) fclose(f);
    fprintf(stderr, "guardian: %d stall(s), %d restart(s)%s\n", nst, restarts, circuit_open ? ", circuit open" : "");
    return 0;
}
