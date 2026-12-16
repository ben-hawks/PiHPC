MPICC  ?= mpicc
CFLAGS ?= -O3 -Wall -fopenmp

nbody: nbody.c
	$(MPICC) $(CFLAGS) -o $@ $< -lm

clean:
	rm -f nbody

.PHONY: clean
