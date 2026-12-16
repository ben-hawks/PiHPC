#!/bin/bash
# scale.sh - submit a strong- or weak-scaling study and a summary job that runs
# after all of them have finished (job dependency: afterany).
#
#   ./scale.sh                 # strong scaling, 1..8 ranks (fits the debug QOS)
#   ./scale.sh weak            # weak scaling
#   RANKS="1 2 4 8 16 32" QOS=regular ./scale.sh strong   # whole cluster
#
# Each run writes pi-<jobid>.out into results-<mode>/ ; the summary job writes
# results-<mode>/summary.txt.
set -euo pipefail
cd "$(dirname "$0")"
MODE=${1:-strong}
RANKS=${RANKS:-"1 2 4 8"}
QOS=${QOS:-debug}
SBATCH=${SBATCH:-sbatch}
module load openmpi 2>/dev/null || true
make -s

out=results-$MODE
mkdir -p "$out"
ids=()
for n in $RANKS; do
    nodes=$(( (n + 3) / 4 ))                     # 4 cores per Pi
    id=$($SBATCH --parsable -q "$QOS" -N "$nodes" -n "$n" -J "pi-$MODE-$n" \
         -o "$out/pi-%j.out" --export=ALL,MODE="$MODE" pi.sbatch)
    echo "submitted $n rank(s) on $nodes node(s): job $id"
    ids+=("$id")
done
dep=$(IFS=:; echo "${ids[*]}")
sid=$($SBATCH --parsable -q "$QOS" -C cpu -N 1 -n 1 -t 00:02:00 -J pi-summary \
      -o "$out/summary-%j.out" --dependency="afterany:$dep" \
      --wrap="./summary.sh $out > $out/summary.txt; cat $out/summary.txt")
echo "summary job $sid will run after: $dep"
echo "watch with: squeue --me     then: cat $out/summary.txt"
