#define _POSIX_C_SOURCE 200809L
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

#include "parse_args.h"

int main(int argc, char **argv)
{
    long mb = 64, duration_s = 10;
    int opt;
    while ((opt = getopt(argc, argv, "m:d:")) != -1) {
        switch (opt) {
        case 'm':
            if (parse_long_option(argv[0], 'm', optarg, 1, LONG_MAX, &mb) != 0) return 2;
            break;
        case 'd':
            if (parse_long_option(argv[0], 'd', optarg, 1, LONG_MAX, &duration_s) != 0) return 2;
            break;
        default:
            fprintf(stderr, "usage: %s [-m MB] [-d duration_s]\n", argv[0]);
            return 2;
        }
    }
    if ((uintmax_t)mb > (uintmax_t)SIZE_MAX / (1024U * 1024U)) {
        fprintf(stderr, "%s: memory size is too large\n", argv[0]);
        return 2;
    }
    size_t bytes = (size_t)mb * 1024 * 1024;
    unsigned char *buf = malloc(bytes);
    if (!buf) { perror("malloc"); return 1; }

    time_t duration = (time_t)duration_s;
    if ((long)duration != duration_s) {
        fprintf(stderr, "%s: duration is outside the platform timer range\n", argv[0]);
        free(buf);
        return 2;
    }
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) != 0) {
        perror("clock_gettime");
        free(buf);
        return 1;
    }
    time_t start = t.tv_sec;
    unsigned long passes = 0;
    do {
        for (size_t i = 0; i < bytes; i += 4096)
            *(volatile unsigned char *)(buf + i) = (unsigned char)(i + passes);
        passes++;
        if (clock_gettime(CLOCK_MONOTONIC, &t) != 0) {
            perror("clock_gettime");
            free(buf);
            return 1;
        }
    } while (t.tv_sec - start < duration);

    printf("mem_pressure: %ld MB touched, %lu passes\n", mb, passes);
    free(buf);
    return 0;
}
