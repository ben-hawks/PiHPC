#!/bin/bash
# make-pw-input.sh <alat_bohr> <ecutwfc_Ry> <kgrid> <outdir> - pw.x SCF input for bulk silicon
set -euo pipefail
a=$1; ecut=$2; k=$3; outdir=$4
cat <<EOT
 &control
    calculation = 'scf'
    prefix      = 'si_$a'
    pseudo_dir  = './'
    outdir      = '$outdir'
    tprnfor     = .false.
 /
 &system
    ibrav     = 2              ! face-centred cubic lattice
    celldm(1) = $a             ! lattice constant in bohr (1 bohr = 0.529177 Angstrom)
    nat       = 2              ! diamond structure: 2 atoms per primitive cell
    ntyp      = 1
    ecutwfc   = $ecut          ! plane-wave cutoff (Ry): the main accuracy knob
 /
 &electrons
    conv_thr  = 1.0d-8
 /
ATOMIC_SPECIES
 Si  28.086  Si.pz-tm.UPF
ATOMIC_POSITIONS alat
 Si 0.00 0.00 0.00
 Si 0.25 0.25 0.25
K_POINTS automatic
 $k $k $k 1 1 1
EOT
