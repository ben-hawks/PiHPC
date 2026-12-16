# Plain C + OpenMP: no MPI needed. -march=native is deliberately NOT used, so the
# binary built on the login node also runs on every compute node.
CC     ?= gcc
CFLAGS ?= -O3 -Wall -fopenmp

stream: stream.c
	$(CC) $(CFLAGS) -o $@ $< -lm

clean:
	rm -f stream

.PHONY: clean
