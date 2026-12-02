#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define PIPELINE_PRIO 20
#define TICK_NS 1000000LL /* 1 ms period -> ~1000 samples/s */

typedef struct {
    int cpu_hogs;
    int hog_priority;
    int flood_rate;
    int memory_mb;
    int crash_at_ms;
    int duration_s;
    unsigned int seed;
} config_t;

typedef struct {
    uint64_t seq;
    struct timespec t0;
    uint32_t sample_val;
    uint32_t alert_flag;
} pipe_msg_t;

static volatile sig_atomic_t g_stop = 0;

static void handle_sigterm(int sig) {
    (void)sig;
    g_stop = 1;
}

static int64_t timespec_diff_ns(const struct timespec *a, const struct timespec *b) {
    return (int64_t)(a->tv_sec - b->tv_sec) * 1000000000LL + (int64_t)(a->tv_nsec - b->tv_nsec);
}

static void timespec_add_ns(struct timespec *ts, int64_t ns) {
    ts->tv_nsec += ns;
    while (ts->tv_nsec >= 1000000000LL) {
        ts->tv_sec += 1;
        ts->tv_nsec -= 1000000000LL;
    }
}

static int parse_json_int(const char *buf, const char *key, int default_val) {
    char pattern[64];
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    const char *p = strstr(buf, pattern);
    if (!p) return default_val;
    p = strchr(p + strlen(pattern), ':');
    if (!p) return default_val;
    return atoi(p + 1);
}

static int load_config(const char *path, config_t *cfg) {
    FILE *fp = fopen(path, "rb");
    if (!fp) {
        perror("fopen config");
        return -1;
    }
    char buf[4096];
    size_t n = fread(buf, 1, sizeof(buf) - 1, fp);
    fclose(fp);
    buf[n] = '\0';

    cfg->cpu_hogs = parse_json_int(buf, "cpu_hogs", 0);
    cfg->hog_priority = parse_json_int(buf, "hog_priority", 10);
    cfg->flood_rate = parse_json_int(buf, "flood_rate", 0);
    cfg->memory_mb = parse_json_int(buf, "memory_mb", 0);
    cfg->crash_at_ms = parse_json_int(buf, "crash_at_ms", 0);
    cfg->duration_s = parse_json_int(buf, "duration_s", 10);
    cfg->seed = (unsigned int)parse_json_int(buf, "seed", 1);
    return 0;
}

static void set_sched_fifo(int qnx_like_prio, const char *role) {
    int pmin = sched_get_priority_min(SCHED_FIFO);
    int pmax = sched_get_priority_max(SCHED_FIFO);
    if (pmin < 0 || pmax < 0) return;

    /* Map QNX-style 1..63 priority into Linux SCHED_FIFO range */
    int clamped = qnx_like_prio < 1 ? 1 : (qnx_like_prio > 63 ? 63 : qnx_like_prio);
    int prio = pmin + ((clamped - 1) * (pmax - pmin)) / 62;

    struct sched_param sp;
    memset(&sp, 0, sizeof(sp));
    sp.sched_priority = prio;
    if (sched_setscheduler(0, SCHED_FIFO, &sp) != 0) {
        fprintf(stderr, "[linux_baseline] warn: SCHED_FIFO prio %d failed for %s (%s); continuing under default scheduler\n",
                prio, role, strerror(errno));
    }
}

static ssize_t read_full(int fd, void *buf, size_t count) {
    size_t done = 0;
    uint8_t *p = (uint8_t *)buf;
    while (done < count) {
        ssize_t r = read(fd, p + done, count - done);
        if (r == 0) return (ssize_t)done;
        if (r < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        done += (size_t)r;
    }
    return (ssize_t)done;
}

static ssize_t write_full(int fd, const void *buf, size_t count) {
    size_t done = 0;
    const uint8_t *p = (const uint8_t *)buf;
    while (done < count) {
        ssize_t w = write(fd, p + done, count - done);
        if (w < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        done += (size_t)w;
    }
    return (ssize_t)done;
}

static void run_sensor(int write_fd, const config_t *cfg, const char *dropped_path) {
    set_sched_fifo(PIPELINE_PRIO, "sensor");
    signal(SIGPIPE, SIG_IGN);

    struct timespec next_tick, end_time;
    clock_gettime(CLOCK_MONOTONIC, &next_tick);
    end_time = next_tick;
    end_time.tv_sec += cfg->duration_s;

    uint64_t seq = 0;
    uint64_t dropped = 0;
    unsigned int rng = cfg->seed;

    while (1) {
        timespec_add_ns(&next_tick, TICK_NS);
        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next_tick, NULL) == EINTR) {
        }

        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        if (timespec_diff_ns(&now, &end_time) >= 0) break;

        pipe_msg_t msg;
        msg.seq = seq++;
        msg.t0 = now;
        rng = rng * 1664525u + 1013904223u;
        msg.sample_val = (rng >> 16) % 1000u;
        msg.alert_flag = 0;

        ssize_t w = write(write_fd, &msg, sizeof(msg));
        if (w != (ssize_t)sizeof(msg)) {
            dropped++;
        }
    }

    /* Send sentinel seq = UINT64_MAX to stop downstream */
    pipe_msg_t done_msg;
    memset(&done_msg, 0, sizeof(done_msg));
    done_msg.seq = UINT64_MAX;
    int flags = fcntl(write_fd, F_GETFL, 0);
    if (flags >= 0) fcntl(write_fd, F_SETFL, flags & ~O_NONBLOCK);
    write_full(write_fd, &done_msg, sizeof(done_msg));

    FILE *dfp = fopen(dropped_path, "w");
    if (dfp) {
        fprintf(dfp, "%llu\n", (unsigned long long)dropped);
        fclose(dfp);
    }
    _exit(0);
}

static void run_safety(int read_fd, int write_fd) {
    set_sched_fifo(PIPELINE_PRIO, "safety");
    signal(SIGPIPE, SIG_IGN);

    pipe_msg_t msg;
    while (1) {
        ssize_t r = read_full(read_fd, &msg, sizeof(msg));
        if (r <= 0 || r != (ssize_t)sizeof(msg)) break;
        if (msg.seq == UINT64_MAX) {
            write_full(write_fd, &msg, sizeof(msg));
            break;
        }
        msg.alert_flag = (msg.sample_val > 900u) ? 1u : 0u;
        if (write_full(write_fd, &msg, sizeof(msg)) < 0) break;
    }
    _exit(0);
}

static void run_alert(int read_fd, const char *csv_path, const char *count_path) {
    set_sched_fifo(PIPELINE_PRIO, "alert");
    FILE *fp = fopen(csv_path, "w");
    if (!fp) {
        perror("fopen latencies.csv");
        _exit(1);
    }

    uint64_t n_samples = 0;
    pipe_msg_t msg;
    while (1) {
        ssize_t r = read_full(read_fd, &msg, sizeof(msg));
        if (r <= 0 || r != (ssize_t)sizeof(msg)) break;
        if (msg.seq == UINT64_MAX) break;

        struct timespec t1;
        clock_gettime(CLOCK_MONOTONIC, &t1);
        int64_t us = timespec_diff_ns(&t1, &msg.t0) / 1000LL;
        if (us < 0) us = 0;
        fprintf(fp, "%lld\n", (long long)us);
        n_samples++;
    }
    fclose(fp);

    FILE *cfp = fopen(count_path, "w");
    if (cfp) {
        fprintf(cfp, "%llu\n", (unsigned long long)n_samples);
        fclose(cfp);
    }
    _exit(0);
}

static void run_cpu_hog(int hog_priority) {
    set_sched_fifo(hog_priority, "cpu_hog");
    signal(SIGTERM, handle_sigterm);
    volatile uint64_t acc = 1;
    while (!g_stop) {
        acc = acc * 6364136223846793005ULL + 1ULL;
    }
    _exit(0);
}

static void run_mem_hog(int memory_mb) {
    signal(SIGTERM, handle_sigterm);
    size_t bytes = (size_t)memory_mb * 1024ULL * 1024ULL;
    uint8_t *buf = (uint8_t *)malloc(bytes);
    if (!buf) _exit(1);
    memset(buf, 0x5A, bytes);
    size_t idx = 0;
    while (!g_stop) {
        buf[idx] ^= 0xFF;
        idx = (idx + 4096) % bytes;
        if (idx == 0) {
            struct timespec ts = {0, 1000000L};
            nanosleep(&ts, NULL);
        }
    }
    free(buf);
    _exit(0);
}

static void run_flood_injector(int flood_rate) {
    signal(SIGTERM, handle_sigterm);
    int fds[2];
    if (pipe(fds) != 0) _exit(1);
    fcntl(fds[0], F_SETFL, O_NONBLOCK);
    fcntl(fds[1], F_SETFL, O_NONBLOCK);

    int64_t interval_ns = flood_rate > 0 ? (1000000000LL / flood_rate) : 1000000000LL;
    struct timespec next_t;
    clock_gettime(CLOCK_MONOTONIC, &next_t);
    uint8_t payload[64] = {0};

    while (!g_stop) {
        timespec_add_ns(&next_t, interval_ns);
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next_t, NULL);
        ssize_t nw = write(fds[1], payload, sizeof(payload));
        ssize_t nr = read(fds[0], payload, sizeof(payload));
        (void)nw;
        (void)nr;
    }
    close(fds[0]);
    close(fds[1]);
    _exit(0);
}

static uint64_t read_u64_file(const char *path) {
    FILE *fp = fopen(path, "r");
    if (!fp) return 0;
    unsigned long long v = 0;
    if (fscanf(fp, "%llu", &v) != 1) v = 0;
    fclose(fp);
    return (uint64_t)v;
}

int main(int argc, char **argv) {
    const char *cfg_path = NULL;
    const char *out_dir = ".";

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--cfg") == 0 && i + 1 < argc) {
            cfg_path = argv[++i];
        } else if (strcmp(argv[i], "--out") == 0 && i + 1 < argc) {
            out_dir = argv[++i];
        }
    }
    if (!cfg_path) {
        fprintf(stderr, "Usage: %s --cfg <config.json> [--out <dir>]\n", argv[0]);
        return 2;
    }

    config_t cfg;
    if (load_config(cfg_path, &cfg) != 0) return 1;
    mkdir(out_dir, 0755);

    char csv_path[512], summary_path[512], dropped_path[512], count_path[512];
    snprintf(csv_path, sizeof(csv_path), "%s/latencies.csv", out_dir);
    snprintf(summary_path, sizeof(summary_path), "%s/summary.json", out_dir);
    snprintf(dropped_path, sizeof(dropped_path), "%s/.dropped.tmp", out_dir);
    snprintf(count_path, sizeof(count_path), "%s/.count.tmp", out_dir);

    int pipe_s2f[2], pipe_f2a[2];
    if (pipe(pipe_s2f) != 0 || pipe(pipe_f2a) != 0) {
        perror("pipe");
        return 1;
    }
    /* Non-blocking write on sensor side so backpressure counts dropped messages */
    int sflags = fcntl(pipe_s2f[1], F_GETFL, 0);
    if (sflags >= 0) fcntl(pipe_s2f[1], F_SETFL, sflags | O_NONBLOCK);

    /* Start fault injectors */
    pid_t hog_pids[64];
    int n_hogs = cfg.cpu_hogs < 0 ? 0 : (cfg.cpu_hogs > 64 ? 64 : cfg.cpu_hogs);
    for (int i = 0; i < n_hogs; i++) {
        hog_pids[i] = fork();
        if (hog_pids[i] == 0) run_cpu_hog(cfg.hog_priority);
    }

    pid_t mem_pid = -1;
    if (cfg.memory_mb > 0) {
        mem_pid = fork();
        if (mem_pid == 0) run_mem_hog(cfg.memory_mb);
    }

    pid_t flood_pid = -1;
    if (cfg.flood_rate > 0) {
        flood_pid = fork();
        if (flood_pid == 0) run_flood_injector(cfg.flood_rate);
    }

    /* Start pipeline: alert, safety, sensor */
    pid_t alert_pid = fork();
    if (alert_pid == 0) {
        close(pipe_s2f[0]);
        close(pipe_s2f[1]);
        close(pipe_f2a[1]);
        run_alert(pipe_f2a[0], csv_path, count_path);
    }

    pid_t safety_pid = fork();
    if (safety_pid == 0) {
        close(pipe_s2f[1]);
        close(pipe_f2a[0]);
        run_safety(pipe_s2f[0], pipe_f2a[1]);
    }

    pid_t sensor_pid = fork();
    if (sensor_pid == 0) {
        close(pipe_s2f[0]);
        close(pipe_f2a[0]);
        close(pipe_f2a[1]);
        run_sensor(pipe_s2f[1], &cfg, dropped_path);
    }

    /* Supervisor: inject crash at crash_at_ms if configured, measure recovery */
    int restarts = 0;
    double recovery_ms[8];
    if (cfg.crash_at_ms > 0) {
        struct timespec crash_wait = {cfg.crash_at_ms / 1000, (cfg.crash_at_ms % 1000) * 1000000L};
        nanosleep(&crash_wait, NULL);

        /* Only trigger crash if sensor is still running */
        if (waitpid(sensor_pid, NULL, WNOHANG) == 0) {
            struct timespec t_kill, t_up;
            clock_gettime(CLOCK_MONOTONIC, &t_kill);
            kill(safety_pid, SIGKILL);
            waitpid(safety_pid, NULL, 0);

            safety_pid = fork();
            if (safety_pid == 0) {
                close(pipe_s2f[1]);
                close(pipe_f2a[0]);
                run_safety(pipe_s2f[0], pipe_f2a[1]);
            }
            clock_gettime(CLOCK_MONOTONIC, &t_up);
            recovery_ms[restarts++] = (double)timespec_diff_ns(&t_up, &t_kill) / 1e6;
        }
    }

    /* Wait for pipeline completion */
    waitpid(sensor_pid, NULL, 0);
    close(pipe_s2f[0]);
    close(pipe_s2f[1]);
    waitpid(safety_pid, NULL, 0);
    close(pipe_f2a[0]);
    close(pipe_f2a[1]);
    waitpid(alert_pid, NULL, 0);

    /* Stop fault injectors */
    for (int i = 0; i < n_hogs; i++) {
        if (hog_pids[i] > 0) {
            kill(hog_pids[i], SIGTERM);
            waitpid(hog_pids[i], NULL, 0);
        }
    }
    if (mem_pid > 0) {
        kill(mem_pid, SIGTERM);
        waitpid(mem_pid, NULL, 0);
    }
    if (flood_pid > 0) {
        kill(flood_pid, SIGTERM);
        waitpid(flood_pid, NULL, 0);
    }

    uint64_t n_samples = read_u64_file(count_path);
    uint64_t dropped = read_u64_file(dropped_path);
    remove(count_path);
    remove(dropped_path);

    FILE *sfp = fopen(summary_path, "w");
    if (sfp) {
        fprintf(sfp, "{\n  \"n_samples\": %llu,\n  \"restarts\": %d,\n  \"recovery_ms\": [",
                (unsigned long long)n_samples, restarts);
        for (int i = 0; i < restarts; i++) {
            fprintf(sfp, "%s%.3f", i > 0 ? ", " : "", recovery_ms[i]);
        }
        fprintf(sfp, "],\n  \"dropped\": %llu\n}\n", (unsigned long long)dropped);
        fclose(sfp);
    }
    return 0;
}
