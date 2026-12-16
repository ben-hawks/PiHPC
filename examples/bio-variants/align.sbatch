#!/bin/bash
# align.sbatch - pipeline step 2: a JOB ARRAY, one task per sample.
#   reads --bwa mem--> alignments --samtools sort--> BAM --bcftools--> variant calls (VCF)
# %4 = at most 4 array tasks run at the same time (be nice to other users).
#SBATCH -J bio-align
#SBATCH -q shared
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -n 1
#SBATCH --cpus-per-task=2
#SBATCH --mem=300M
#SBATCH -t 00:10:00
#SBATCH --array=0-7%4
#SBATCH -o %x-%A_%a.out           # %A = array job id, %a = task index
##SBATCH -A m0001

set -euo pipefail
module load bio
DATA=${DATA:-${SCRATCH:-$PWD}/bio-variants}
s=$(printf 'sample%02d' "$SLURM_ARRAY_TASK_ID")
T=$SLURM_CPUS_PER_TASK

echo "task $SLURM_ARRAY_TASK_ID of array job $SLURM_ARRAY_JOB_ID: $s on $(hostname)"
bwa mem -t "$T" -R "@RG\tID:$s\tSM:$s" "$DATA/ref.fa" "$DATA/$s.fq" 2> "$DATA/$s.bwa.log" |
    samtools sort -@ "$T" -m 100M -o "$DATA/$s.bam" -
samtools index "$DATA/$s.bam"
samtools flagstat "$DATA/$s.bam" | head -5
bcftools mpileup -Ou -f "$DATA/ref.fa" "$DATA/$s.bam" 2>/dev/null |
    bcftools call --ploidy 1 -mv -Ov -o "$DATA/$s.vcf"
echo "$s: $(grep -vc '^#' "$DATA/$s.vcf") variants called"
