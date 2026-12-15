/* guardian.c - watchdog supervisor. Watches the safety loop's shared-memory heartbeat.
 * If it stalls longer than -t ms, kills every managed service (process group), waits for
 * the heartbeat to resume, and restarts services with exponential backoff (circuit breaker
 * after -M restarts). Run it at a priority ABOVE every service it manages (-r).
 * QNX behavior of shm, process groups and priorities is UNVERIFIED.
 * Usage: guardian -d secs [-n shm] [-t stall_ms] [-i poll_ms] [-w warmup_s] [-r prio]
 *                 [-S service_prio] [-B backoff_ms] [-M max_restarts] [-o out.json] -x "cmd" ... */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "hb.h"
#include "parse_args.h"

#define MAX_SVC 8
#define MAX_STALLS 64
#define CLEANUP_POLLS 200

struct svc {
    const char *cmd;
    pid_t pid, pgid;
    int running, exited, reaped, group_ready, group_signal_sent, identity_lost;
};
struct stall { int64_t start, detected, killed, resumed; };

static int now_ns(int64_t *value)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) != 0) return -1;
    if (t.tv_sec < 0 || t.tv_nsec < 0 || t.tv_nsec >= 1000000000L ||
        (uint64_t)t.tv_sec >
            ((uint64_t)INT64_MAX - (uint64_t)t.tv_nsec) / 1000000000ULL) {
        errno = EOVERFLOW;
        return -1;
    }
    *value = (int64_t)t.tv_sec * 1000000000LL + t.tv_nsec;
    return 0;
}

static int sleep_ms(long ms)
{
    struct timespec ts = { ms / 1000, (ms % 1000) * 1000000L };
    int rc;
    do {
        rc = clock_nanosleep(CLOCK_MONOTONIC, 0, &ts, &ts);
    } while (rc == EINTR);
    if (rc != 0) {
        errno = rc;
        return -1;
    }
    return 0;
}

static int release_heartbeat(struct ub_hb *hb, const char *name)
{
    int failed = 0;
    if (munmap(hb, sizeof *hb) != 0) {
        fprintf(stderr, "GUARDIAN INVALID: heartbeat unmap failed: %s\n", strerror(errno));
        failed = 1;
    }
    if (shm_unlink(name) != 0 && errno != ENOENT) {
        fprintf(stderr, "GUARDIAN INVALID: heartbeat unlink failed: %s\n", strerror(errno));
        failed = 1;
    }
    return failed ? -1 : 0;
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

static int check_service(struct svc *s)
{
    if (!s->running) return 0;
    if (s->exited) return 1;
    siginfo_t info;
    memset(&info, 0, sizeof info);
    int result;
    do {
        result = waitid(P_PID, (id_t)s->pid, &info, WEXITED | WNOHANG | WNOWAIT);
    } while (result != 0 && errno == EINTR);
    if (result == 0 && info.si_pid == 0) return 0;
    if (result == 0 && info.si_pid == s->pid) {
        s->exited = 1;
        return 1;
    }
    if (result == 0) errno = ECHILD;
    if (result != 0 && errno == ECHILD) s->identity_lost = 1;
    fprintf(stderr, "GUARDIAN INVALID: waitid check for service %ld failed: %s\n",
            (long)s->pid, strerror(errno));
    return -1;
}

static int stop_service(struct svc *s)
{
    if (!s->running) return 0;
    if (s->identity_lost) {
        fprintf(stderr, "GUARDIAN INVALID: service %ld ownership was lost; refusing to signal a possibly reused ID\n",
                (long)s->pid);
        return -1;
    }

    int failed = 0;
    if (!s->group_signal_sent) {
        int rc = s->group_ready ? kill(-s->pgid, SIGKILL) : kill(s->pid, SIGKILL);
        int signal_errno = errno;
        s->group_signal_sent = 1;
        if (rc != 0 && signal_errno != ESRCH) {
            fprintf(stderr, "GUARDIAN INVALID: termination signal for service %ld failed: %s\n",
                    (long)s->pid, strerror(signal_errno));
            failed = 1;
            if (s->group_ready && !s->reaped &&
                kill(s->pid, SIGKILL) != 0 && errno != ESRCH) {
                fprintf(stderr, "GUARDIAN INVALID: direct-child termination for service %ld failed: %s\n",
                        (long)s->pid, strerror(errno));
            }
        }
    }

    int status;
    int group_gone = !s->group_ready;
    for (int k = 0; k < CLEANUP_POLLS; k++) {
        if (!s->reaped) {
            pid_t result;
            do {
                result = waitpid(s->pid, &status, WNOHANG);
            } while (result < 0 && errno == EINTR);
            if (result == s->pid) {
                s->reaped = 1;
            } else if (result < 0) {
                if (errno == ECHILD) s->identity_lost = 1;
                fprintf(stderr, "GUARDIAN INVALID: waitpid for service %ld failed: %s\n",
                        (long)s->pid, strerror(errno));
                return -1;
            }
        }

        if (s->group_ready) {
            if (kill(-s->pgid, 0) == 0) {
                group_gone = 0;
            } else if (errno == ESRCH) {
                group_gone = 1;
            } else {
                fprintf(stderr, "GUARDIAN INVALID: process-group status for service %ld failed: %s\n",
                        (long)s->pid, strerror(errno));
                failed = 1;
                group_gone = 0;
            }
        }
        if (s->reaped && group_gone) {
            s->running = 0;
            return failed ? -1 : 0;
        }
        if (sleep_ms(1) != 0) {
            fprintf(stderr, "GUARDIAN INVALID: cleanup wait failed for service %ld: %s\n",
                    (long)s->pid, strerror(errno));
            return -1;
        }
    }
    fprintf(stderr, "GUARDIAN INVALID: bounded cleanup timed out for service %ld (child_reaped=%d, group_gone=%d)\n",
            (long)s->pid, s->reaped, group_gone);
    return -1;
}

static int kill_all(struct svc *sv, int n)
{
    int failed = 0;
    for (int i = 0; i < n; i++)
        if (stop_service(&sv[i]) != 0) failed = 1;
    return failed ? -1 : 0;
}

static int start_service(struct svc *s, int svc_prio)
{
    s->pid = 0;
    s->pgid = 0;
    s->running = 0;
    s->exited = 0;
    s->reaped = 0;
    s->group_ready = 0;
    s->group_signal_sent = 0;
    s->identity_lost = 0;
    int pipefd[2];
    if (pipe(pipefd) != 0) {
        fprintf(stderr, "GUARDIAN INVALID: startup pipe failed: %s\n", strerror(errno));
        return -1;
    }
    if (fcntl(pipefd[1], F_SETFD, FD_CLOEXEC) != 0) {
        fprintf(stderr, "GUARDIAN INVALID: startup pipe configuration failed: %s\n", strerror(errno));
        close(pipefd[0]);
        close(pipefd[1]);
        return -1;
    }
    pid_t pid = fork();
    if (pid < 0) {
        fprintf(stderr, "GUARDIAN INVALID: fork for service failed: %s\n", strerror(errno));
        close(pipefd[0]);
        close(pipefd[1]);
        return -1;
    }
    if (pid == 0) {
        close(pipefd[0]);
        if (setpgid(0, 0) != 0) {
            int child_errno = errno;
            (void)write(pipefd[1], &child_errno, sizeof child_errno);
            _exit(126);
        }
        reset_sched(svc_prio);
        execl("/bin/sh", "sh", "-c", s->cmd, (char *)NULL);
        int child_errno = errno;
        (void)write(pipefd[1], &child_errno, sizeof child_errno);
        _exit(127);
    }
    close(pipefd[1]);

    int group_ready = 0;
    int setpgid_result = setpgid(pid, pid);
    int setpgid_errno = errno;
    if (setpgid_result == 0 || setpgid_errno == EACCES)
        group_ready = 1;

    int child_errno = 0;
    size_t received = 0;
    int read_failed = 0, read_errno = 0;
    for (;;) {
        ssize_t n = read(pipefd[0], (char *)&child_errno + received,
                         sizeof child_errno - received);
        if (n == 0) break;
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { read_failed = 1; read_errno = errno; break; }
        received += (size_t)n;
        if (received == sizeof child_errno) break;
    }
    close(pipefd[0]);

    if (!group_ready && !read_failed && received == 0 && getpgid(pid) == pid)
        group_ready = 1;
    if (!group_ready && setpgid_errno != ESRCH) {
        fprintf(stderr, "GUARDIAN INVALID: setpgid for service %ld failed: %s\n",
                (long)pid, strerror(setpgid_errno));
    }

    /* This confirms exec and a live shell process, not application readiness. */
    int startup_ok = !read_failed && received == 0 && group_ready;
    int child_exited = 0, child_identity_lost = 0;
    if (startup_ok) {
        struct svc candidate = {
            .cmd = s->cmd, .pid = pid, .pgid = pid, .running = 1,
            .group_ready = 1
        };
        int state = check_service(&candidate);
        startup_ok = state == 0;
        if (state > 0) {
            fprintf(stderr, "GUARDIAN INVALID: service %s exited during startup\n", s->cmd);
            child_exited = candidate.exited;
        }
        child_identity_lost = candidate.identity_lost;
    } else if (received == sizeof child_errno) {
        fprintf(stderr, "GUARDIAN INVALID: service %s could not execute: %s\n",
                s->cmd, strerror(child_errno));
    } else if (read_failed) {
        fprintf(stderr, "GUARDIAN INVALID: startup handshake read for %s failed: %s\n",
                s->cmd, strerror(read_errno));
    } else if (!read_failed) {
        fprintf(stderr, "GUARDIAN INVALID: service %s startup handshake failed\n", s->cmd);
    }

    if (!startup_ok) {
        s->pid = pid;
        s->pgid = group_ready ? pid : 0;
        s->running = 1;
        s->exited = child_exited;
        s->group_ready = group_ready;
        s->identity_lost = child_identity_lost;
        return -1;
    }

    s->pid = pid;
    s->pgid = pid;
    s->running = 1;
    s->exited = 0;
    s->group_ready = 1;
    return 0;
}

static int start_services(struct svc *sv, int n, int svc_prio)
{
    for (int i = 0; i < n; i++) {
        if (start_service(&sv[i], svc_prio) != 0) {
            return kill_all(sv, i + 1) == 0 ? -1 : -2;
        }
    }
    return 0;
}

int main(int argc, char **argv)
{
    const char *shm = "/ub_hb", *outp = NULL;
    long stall_ms = 50, poll_ms = 5, warmup_s = 0, duration_s = 0, backoff_ms = 1000;
    int gprio = 0, sprio = 0, max_restarts = 3, nsvc = 0, opt;
    int64_t wait_end, wait_now, t0, now, stall_ns, duration_ns, warmup_ns;
    int64_t cur_backoff_ns;
    struct svc sv[MAX_SVC];

    while ((opt = getopt(argc, argv, "n:t:i:w:d:r:S:B:M:o:x:")) != -1) {
        long parsed;
        switch (opt) {
        case 'n': shm = optarg; break;
        case 't':
            if (parse_long_option(argv[0], 't', optarg, 1, LONG_MAX, &stall_ms) != 0) goto bad_argument;
            break;
        case 'i':
            if (parse_long_option(argv[0], 'i', optarg, 1, LONG_MAX, &poll_ms) != 0) goto bad_argument;
            break;
        case 'w':
            if (parse_long_option(argv[0], 'w', optarg, 0, LONG_MAX, &warmup_s) != 0) goto bad_argument;
            break;
        case 'd':
            if (parse_long_option(argv[0], 'd', optarg, 1, LONG_MAX, &duration_s) != 0) goto bad_argument;
            break;
        case 'r':
            if (parse_long_option(argv[0], 'r', optarg, 0, INT_MAX, &parsed) != 0) goto bad_argument;
            gprio = (int)parsed;
            break;
        case 'S':
            if (parse_long_option(argv[0], 'S', optarg, 0, INT_MAX, &parsed) != 0) goto bad_argument;
            sprio = (int)parsed;
            break;
        case 'B':
            if (parse_long_option(argv[0], 'B', optarg, 0, LONG_MAX, &backoff_ms) != 0) goto bad_argument;
            break;
        case 'M':
            if (parse_long_option(argv[0], 'M', optarg, 0, INT_MAX, &parsed) != 0) goto bad_argument;
            max_restarts = (int)parsed;
            break;
        case 'o': outp = optarg; break;
        case 'x':
            if (nsvc >= MAX_SVC) { fprintf(stderr, "too many -x services\n"); return 2; }
            sv[nsvc].cmd = optarg; sv[nsvc].pid = 0; sv[nsvc].pgid = 0;
            sv[nsvc].running = 0; sv[nsvc].exited = 0; sv[nsvc].reaped = 0;
            sv[nsvc].group_ready = 0; sv[nsvc].group_signal_sent = 0;
            sv[nsvc].identity_lost = 0; nsvc++;
            break;
        default:
            fprintf(stderr, "usage: %s -d duration_s [-n shm] [-t stall_ms] [-i poll_ms] [-w warmup_s] "
                            "[-r prio] [-S service_prio] [-B backoff_ms] [-M max_restarts] "
                            "[-o out.json] -x cmd ...\n", argv[0]);
            return 2;
        }
    }
    if (duration_s <= 0 || stall_ms <= 0 || poll_ms <= 0 || warmup_s < 0 ||
        backoff_ms < 0 || max_restarts < 0 || gprio < 0 || sprio < 0 || nsvc == 0) {
        fprintf(stderr, "invalid duration, timing, priority, restart limit, or service count\n");
        return 2;
    }
    if ((uint64_t)duration_s > (uint64_t)INT64_MAX / 1000000000ULL ||
        (uint64_t)warmup_s > (uint64_t)INT64_MAX / 1000000000ULL ||
        (uint64_t)stall_ms > (uint64_t)INT64_MAX / 1000000ULL ||
        (uint64_t)backoff_ms > (uint64_t)INT64_MAX / 1000000ULL) {
        fprintf(stderr, "timing arguments exceed monotonic-clock range\n");
        return 2;
    }
    duration_ns = (int64_t)duration_s * 1000000000LL;
    warmup_ns = (int64_t)warmup_s * 1000000000LL;
    stall_ns = (int64_t)stall_ms * 1000000LL;
    cur_backoff_ns = (int64_t)backoff_ms * 1000000LL;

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
    if (!hb) {
        fprintf(stderr, "GUARDIAN INVALID: could not open heartbeat shared memory\n");
        return 1;
    }

    /* Wait until the safety loop is really alive: count must increase while we watch. */
    if (now_ns(&wait_now) != 0) {
        fprintf(stderr, "GUARDIAN INVALID: cannot establish heartbeat timeout: %s\n", strerror(errno));
        (void)release_heartbeat(hb, shm);
        return 1;
    }
    if (wait_now > INT64_MAX - 10LL * 1000000000LL) {
        errno = EOVERFLOW;
        fprintf(stderr, "GUARDIAN INVALID: heartbeat timeout exceeds monotonic-clock range\n");
        (void)release_heartbeat(hb, shm);
        return 1;
    }
    wait_end = wait_now + 10LL * 1000000000LL;
    uint64_t c0 = __atomic_load_n(&hb->count, __ATOMIC_RELAXED);
    for (;;) {
        if (sleep_ms(poll_ms) != 0) {
            fprintf(stderr, "GUARDIAN INVALID: heartbeat wait failed: %s\n", strerror(errno));
            (void)release_heartbeat(hb, shm);
            return 1;
        }
        uint64_t c1 = __atomic_load_n(&hb->count, __ATOMIC_RELAXED);
        if (c1 >= c0 && c1 - c0 > 1 &&
            __atomic_load_n(&hb->last_ns, __ATOMIC_ACQUIRE) != 0) break;
        if (now_ns(&wait_now) != 0) {
            fprintf(stderr, "GUARDIAN INVALID: heartbeat clock read failed: %s\n", strerror(errno));
            (void)release_heartbeat(hb, shm);
            return 1;
        }
        if (wait_now >= wait_end) {
            fprintf(stderr, "GUARDIAN INVALID: no heartbeat from safety loop within 10 s\n");
            (void)release_heartbeat(hb, shm);
            return 4;
        }
    }

    if (now_ns(&t0) != 0) {
        fprintf(stderr, "GUARDIAN INVALID: initial monotonic clock read failed: %s\n", strerror(errno));
        (void)release_heartbeat(hb, shm);
        return 1;
    }
    struct stall st[MAX_STALLS];
    int nst = 0, started = 0, restarts = 0, restart_attempts = 0;
    int recovering = 0, fatal_error = 0, stop_now = 0;
    int64_t rec_hb = 0, restart_due = 0;

    for (;;) {
        if (now_ns(&now) != 0) {
            fprintf(stderr, "GUARDIAN INVALID: monitor clock read failed: %s\n", strerror(errno));
            fatal_error = 1;
            break;
        }
        if (now < t0) {
            fprintf(stderr, "GUARDIAN INVALID: monotonic clock moved backwards\n");
            fatal_error = 1;
            break;
        }
        if (!started && now - t0 >= warmup_ns) {
            if (start_services(sv, nsvc, sprio) != 0) {
                fatal_error = 1;
                stop_now = 1;
                break;
            }
            started = 1;
        }
        if (now - t0 >= duration_ns) break;

        int64_t last = __atomic_load_n(&hb->last_ns, __ATOMIC_ACQUIRE);
        if (last < 0 || last > now) {
            fprintf(stderr, "GUARDIAN INVALID: heartbeat timestamp is outside the monitored clock range\n");
            fatal_error = 1;
            break;
        }

        for (int i = 0; i < nsvc; i++) {
            if (sv[i].running) {
                int state = check_service(&sv[i]);
                if (state > 0) {
                    fprintf(stderr, "GUARDIAN INVALID: managed service %ld exited unexpectedly\n",
                            (long)sv[i].pid);
                    fatal_error = 1;
                    stop_now = 1;
                    break;
                }
                if (state < 0) {
                    fatal_error = 1;
                    stop_now = 1;
                    break;
                }
            }
        }
        if (stop_now) break;

        if (!recovering) {
            if (last != 0 && now - last > stall_ns && nst >= MAX_STALLS) {
                fprintf(stderr, "GUARDIAN INVALID: stall history capacity exceeded\n");
                fatal_error = 1;
                stop_now = 1;
                break;
            }
            if (last != 0 && now - last > stall_ns) {
                if (kill_all(sv, nsvc) != 0) {
                    fatal_error = 1;
                    stop_now = 1;
                    break;
                }
                int64_t killed_at;
                if (now_ns(&killed_at) != 0) {
                    fprintf(stderr, "GUARDIAN INVALID: clock read after service cleanup failed: %s\n",
                            strerror(errno));
                    fatal_error = 1;
                    stop_now = 1;
                    break;
                }
                st[nst].start = last; st[nst].detected = now; st[nst].killed = killed_at; st[nst].resumed = -1;
                rec_hb = last; recovering = 1;
                if (restart_attempts < max_restarts)
                    restart_due = now > INT64_MAX - cur_backoff_ns ? INT64_MAX : now + cur_backoff_ns;
                nst++;
            }
        } else if (last > rec_hb) {
            st[nst - 1].resumed = last;
            recovering = 0;
        }
        if (!recovering && restart_due && now >= restart_due) {
            restart_due = 0;
            restart_attempts++;
            int start_status = start_services(sv, nsvc, sprio);
            if (start_status == 0) {
                restarts++;
            } else {
                fatal_error = 1;
                if (start_status == -2) stop_now = 1;
            }
            cur_backoff_ns = cur_backoff_ns > INT64_MAX / 2 ? INT64_MAX : cur_backoff_ns * 2;
        }
        if (stop_now) break;
        if (sleep_ms(poll_ms) != 0) {
            fprintf(stderr, "GUARDIAN INVALID: monitor sleep failed: %s\n", strerror(errno));
            fatal_error = 1;
            break;
        }
    }

    if (kill_all(sv, nsvc) != 0) fatal_error = 1;
    if (release_heartbeat(hb, shm) != 0) fatal_error = 1;

    int circuit_open = (nst > 0 && restart_attempts >= max_restarts);
    FILE *f = outp ? fopen(outp, "w") : stdout;
    if (!f) {
        fprintf(stderr, "GUARDIAN INVALID: cannot open output file %s: %s\n", outp, strerror(errno));
        f = stdout;
        fatal_error = 1;
    }
    int output_failed = 0, output_errno = 0;
    if (fprintf(f, "{\"stalls\":[") < 0) { output_failed = 1; output_errno = errno; }
    for (int i = 0; i < nst; i++) {
        double a = (st[i].start - t0) / 1e6, b = (st[i].detected - t0) / 1e6, c = (st[i].killed - t0) / 1e6;
        double r = st[i].resumed < 0 ? -1.0 : (st[i].resumed - t0) / 1e6;
        double down = st[i].resumed < 0 ? -1.0 : (st[i].resumed - st[i].start) / 1e6;
        if (fprintf(f, "%s{\"stall_start_ms\":%.1f,\"detected_ms\":%.1f,\"killed_ms\":%.1f,"
                      "\"resumed_ms\":%.1f,\"down_ms\":%.1f}", i ? "," : "", a, b, c, r, down) < 0)
            { output_failed = 1; output_errno = errno; }
    }
    int64_t final_now = t0;
    if (now_ns(&final_now) != 0) {
        fprintf(stderr, "GUARDIAN INVALID: final monotonic clock read failed: %s\n", strerror(errno));
        fatal_error = 1;
    }
    if (fprintf(f, "],\"restarts\":%d,\"restart_attempts\":%d,\"restart_launches\":%d,\"circuit_open\":%s,"
                   "\"stall_threshold_ms\":%ld,\"duration_ms\":%.1f}\n",
                restarts, restart_attempts, restarts, circuit_open ? "true" : "false",
                stall_ms, (final_now - t0) / 1e6) < 0)
        { output_failed = 1; output_errno = errno; }
    if (fflush(f) != 0) { output_failed = 1; output_errno = errno; }
    if (f != stdout && fclose(f) != 0) { output_failed = 1; output_errno = errno; }
    if (output_failed) {
        fprintf(stderr, "GUARDIAN INVALID: writing output failed: %s\n",
                output_errno ? strerror(output_errno) : "I/O error");
        fatal_error = 1;
    }
    fprintf(stderr, "guardian: %d stall(s), %d restart attempts, %d launch-confirmed restart(s)%s; "
                    "application readiness is not verified\n",
            nst, restart_attempts, restarts, circuit_open ? ", circuit open" : "");
    return fatal_error ? 1 : 0;

bad_argument:
    fprintf(stderr, "invalid numeric argument for option -%c\n", opt);
    return 2;
}
