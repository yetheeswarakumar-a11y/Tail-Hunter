#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    long mb = 64, duration_s = 10;
    int opt;
    while ((opt = getopt(argc, argv, "m:d:")) != -1) {
        switch (opt) {
        case 'm': mb = atol(optarg); break;
        case 'd': duration_s = atol(optarg); break;
        default:
            fprintf(stderr, "usage: %s [-m MB] [-d duration_s]\n", argv[0]);
            return 2;
        }
    }
    if (mb <= 0 || duration_s <= 0) {
        fprintf(stderr, "MB and duration must be positive\n");
        return 2;
    }
    size_t bytes = (size_t)mb * 1024 * 1024;
    unsigned char *buf = malloc(bytes);
    if (!buf) { perror("malloc"); return 1; }

    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    time_t end = t.tv_sec + duration_s;
    unsigned long passes = 0;
    do {
        for (size_t i = 0; i < bytes; i += 4096)
            *(volatile unsigned char *)(buf + i) = (unsigned char)(i + passes);
        passes++;
        clock_gettime(CLOCK_MONOTONIC, &t);
    } while (t.tv_sec < end);

    printf("mem_pressure: %ld MB touched, %lu passes\n", mb, passes);
    free(buf);
    return 0;
}
