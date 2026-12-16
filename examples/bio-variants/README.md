# bio-variants: a genomics pipeline with job arrays and dependencies

**Domain:** bioinformatics / genomics · **Pattern:** **job array** (one task per sample), **dependency chain** `prep → align[array] → summary` with `afterok`, `shared` QOS · **Size:** 1 core to 2 cores per task, 8 tasks · **Runtime:** about 3–6 minutes in total (estimate for a Pi 3B+)

## Background

Sequencing machines read DNA as millions of short fragments ("reads"). To find how an
individual differs from the reference genome, we **align** each read to the reference
(BWA-MEM), **sort** and index the alignments (SAMtools), and **call variants**
(BCFtools): positions where the reads consistently disagree with the reference. Real
studies repeat this for hundreds or thousands of samples. Each sample is independent,
so the workload is "embarrassingly parallel", and it is a natural fit for **Slurm job
arrays**.

No data is downloaded. `simulate.py` makes a synthetic 200 kb bacterial-like genome, 8
samples that each carry 60 known SNPs (half of them shared, half private), and 20×
coverage of 100 bp reads with 0.5% sequencing errors. Because we planted the SNPs, we
can measure how well the pipeline finds them.

## The workflow

```
prep.sbatch      simulate data, bwa index           (1 job)
   │ afterok
align.sbatch     bwa mem | samtools sort, bcftools  (array 0-7, at most 4 at once: %4)
   │ afterok      (waits for ALL array tasks to succeed)
summary.sbatch   compare.py: precision / recall     (1 job)
```

`pipeline.sh` submits all three, capturing job IDs with `sbatch --parsable`. Data lives
in `$SCRATCH/bio-variants/`: big intermediate files that can be regenerated belong in
scratch. A reference genome that your whole group uses would live in your project's
`$CFS` directory instead.

## Run it

```bash
cp -r /global/common/software/examples/bio-variants $SCRATCH/ && cd $SCRATCH/bio-variants
./pipeline.sh
squeue --me          # align and summary show (Dependency) until their turn
cat bio-summary-<id>.out
./check.sh
```

Inside an array task, `$SLURM_ARRAY_TASK_ID` selects the sample. The output files are
named `bio-align-<arrayjob>_<task>.out`.

## Expected output

```
sample      truth called    TP    FP    FN
sample00       60     60    60     0     0
...
RESULT samples=8 precision=1.000 recall=1.000
```

## Things to try

1. Make the data harder: edit `prep.sbatch` to pass `--coverage 5` or `--error 0.02` to
   `simulate.py`. Precision and recall drop. Why?
2. Kill one array task (`scancel <arrayjob>_3`). What happens to the summary job? (It
   stays pending with reason `DependencyNeverSatisfied`. Then try `afterany`.)
3. Re-run just one sample: `sbatch --array=3 align.sbatch`.
4. Change the throttle `%4` to `%8` and watch `squeue`.

## Scaling knobs

`NSAMPLES` (passed through `pipeline.sh`), `--length`, `--coverage` and `--snps` in `simulate.py`.

## Software

BWA (GPL-3.0), SAMtools / BCFtools (MIT/Expat), all from Debian packages.
