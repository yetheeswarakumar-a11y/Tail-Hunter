#ifndef QNX_GATE_PARSE_ARGS_H
#define QNX_GATE_PARSE_ARGS_H

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>

static int parse_long_option(const char *program, int option, const char *text,
                             long min_value, long max_value, long *value)
{
    char *end = NULL;
    long parsed;

    if (text == NULL || value == NULL || min_value > max_value) goto invalid;
    errno = 0;
    parsed = strtol(text, &end, 10);
    if (errno == ERANGE || end == text || *end != '\0' ||
        parsed < min_value || parsed > max_value) goto invalid;
    *value = parsed;
    return 0;

invalid:
    fprintf(stderr, "%s: invalid value for -%c: '%s' (expected integer in range %ld..%ld)\n",
            program, option, text ? text : "(null)", min_value, max_value);
    return -1;
}

#endif
