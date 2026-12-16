#!/bin/bash
# pipeline.sh - submit the whole workflow with job dependencies:
#   prep  --afterok-->  align (array, 8 tasks)  --afterok-->  summary
# Each job only starts when the previous one finished successfully.
set -euo pipefail
cd "$(dirname "$0")"
SBATCH=${SBATCH:-sbatch}
N=${NSAMPLES:-8}
export NSAMPLES=$N

prep=$($SBATCH --parsable prep.sbatch)
echo "prep     job $prep"
align=$($SBATCH --parsable --array=0-$((N - 1))%4 --dependency=afterok:"$prep" align.sbatch)
echo "align    job $align (array 0-$((N - 1)), starts after $prep succeeds)"
summ=$($SBATCH --parsable --dependency=afterok:"$align" summary.sbatch)
echo "summary  job $summ (starts after ALL array tasks of $align succeed)"
echo
echo "Watch:  squeue --me      (look for 'Dependency' in the NODELIST(REASON) column)"
echo "Result: cat bio-summary-$summ.out"
