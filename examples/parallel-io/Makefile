# Parallel I/O example. Needs the MPI flavour of HDF5 (Debian: libhdf5-mpi-dev),
# found through pkg-config. The hdf5 module sets HDF5_PC to the flavour of the MPI it
# loads (hdf5-openmpi / hdf5-mpich); the default follows Debian's default MPI.
# Build without HDF5:  make NOHDF5=1
MPICC  ?= mpicc
CFLAGS ?= -O2 -Wall
HDF5_PC ?= hdf5-mpi

ifdef NOHDF5
H5FLAGS = -DNOHDF5
H5LIBS  =
else
H5FLAGS = $(shell pkg-config --cflags $(HDF5_PC))
H5LIBS  = $(shell pkg-config --libs $(HDF5_PC))
endif

pio: pio.c
	$(MPICC) $(CFLAGS) $(H5FLAGS) -o $@ $< $(H5LIBS)

clean:
	rm -f pio

.PHONY: clean
