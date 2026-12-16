MPIF90  ?= mpif90
FFLAGS  ?= -O2 -Wall

swe: swe.f90
	$(MPIF90) $(FFLAGS) -o $@ $<

clean:
	rm -f swe *.mod

.PHONY: clean
