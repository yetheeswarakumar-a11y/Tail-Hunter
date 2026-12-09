#ifndef UB_HB_H
#define UB_HB_H
/* Shared heartbeat between safety_loop (writer) and guardian (reader).
 * POSIX shared memory: shm_open + mmap. QNX behavior UNVERIFIED. */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

struct ub_hb {
    int64_t last_ns;   /* CLOCK_MONOTONIC time of the latest heartbeat, 0 = none yet */
    uint64_t count;    /* number of heartbeats written */
};

static inline struct ub_hb *ub_hb_open(const char *name)
{
    int fd = shm_open(name, O_CREAT | O_RDWR, 0666);
    if (fd < 0) { perror("shm_open"); return NULL; }
    if (ftruncate(fd, (off_t)sizeof(struct ub_hb)) != 0) { perror("ftruncate"); close(fd); return NULL; }
    void *p = mmap(NULL, sizeof(struct ub_hb), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (p == MAP_FAILED) { perror("mmap"); return NULL; }
    return (struct ub_hb *)p;
}
#endif
