MPICC  ?= mpicc
CFLAGS ?= -O3 -Wall -fopenmp

heat2d: heat2d.c
	$(MPICC) $(CFLAGS) -o $@ $< -lm

clean:
	rm -f heat2d

.PHONY: clean
