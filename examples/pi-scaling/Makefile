MPICC  ?= mpicc
CFLAGS ?= -O2 -Wall

pi: pi.c
	$(MPICC) $(CFLAGS) -o $@ $< -lm

clean:
	rm -f pi

.PHONY: clean
