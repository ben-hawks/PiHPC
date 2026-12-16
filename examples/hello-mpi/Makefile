# Build with the MPI compiler wrapper from the loaded module (module load openmpi).
MPICC  ?= mpicc
CFLAGS ?= -O2 -Wall

hello: hello.c
	$(MPICC) $(CFLAGS) -o $@ $<

clean:
	rm -f hello

.PHONY: clean
