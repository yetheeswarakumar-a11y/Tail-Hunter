CC := gcc
CFLAGS := -O2 -Wall -Wextra -std=c11

all: safety_loop

safety_loop: safety_loop.c
	$(CC) $(CFLAGS) -o $@ $< -lm

clean:
	rm -f safety_loop latencies.csv summary.json

.PHONY: all clean
