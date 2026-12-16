#!/usr/bin/env python3
"""simulate.py - make a synthetic genome, per-sample mutations, and sequencing reads.

Everything is generated from a fixed random seed, so no data has to be downloaded and
every run is reproducible. Pure Python standard library.

  ref.fa                    reference genome (one chromosome, "chrT")
  truth_<sample>.tsv        the SNPs we planted in each sample (position, ref, alt)
  <sample>.fq               single-end reads of the sample's genome, with sequencing errors

usage: simulate.py <outdir> [--samples 8] [--length 200000] [--coverage 20] [--snps 60]
"""
import argparse
import os
import random

p = argparse.ArgumentParser()
p.add_argument("outdir")
p.add_argument("--samples", type=int, default=8)
p.add_argument("--length", type=int, default=200_000, help="genome length (bp)")
p.add_argument("--coverage", type=float, default=20.0, help="mean read depth")
p.add_argument("--snps", type=int, default=60, help="SNPs per sample")
p.add_argument("--readlen", type=int, default=100)
p.add_argument("--error", type=float, default=0.005, help="per-base sequencing error rate")
p.add_argument("--seed", type=int, default=2026)
a = p.parse_args()
os.makedirs(a.outdir, exist_ok=True)
rng = random.Random(a.seed)

# reference: ~41% GC like many bacteria
ref = "".join(rng.choices("ACGT", weights=[0.295, 0.205, 0.205, 0.295], k=a.length))
with open(os.path.join(a.outdir, "ref.fa"), "w") as f:
    f.write(">chrT synthetic Tiny Titan genome\n")
    for i in range(0, len(ref), 60):
        f.write(ref[i:i + 60] + "\n")

comp = str.maketrans("ACGT", "TGCA")
nreads = int(a.coverage * a.length / a.readlen)
for s in range(a.samples):
    name = f"sample{s:02d}"
    # half of the SNPs are shared by all samples ("population" variants), half are private
    shared = random.Random(a.seed + 1).sample(range(200, a.length - 200), a.snps // 2)
    private = rng.sample(range(200, a.length - 200), a.snps - a.snps // 2)
    genome = list(ref)
    with open(os.path.join(a.outdir, f"truth_{name}.tsv"), "w") as f:
        f.write("#pos\tref\talt\n")
        for pos in sorted(set(shared + private)):
            alt = rng.choice([b for b in "ACGT" if b != ref[pos]])
            genome[pos] = alt
            f.write(f"{pos + 1}\t{ref[pos]}\t{alt}\n")  # 1-based like VCF
    genome = "".join(genome)
    with open(os.path.join(a.outdir, f"{name}.fq"), "w") as f:
        for r in range(nreads):
            start = rng.randrange(0, a.length - a.readlen)
            read = list(genome[start:start + a.readlen])
            for i in range(a.readlen):  # sequencing errors
                if rng.random() < a.error:
                    read[i] = rng.choice([b for b in "ACGT" if b != read[i]])
            read = "".join(read)
            if rng.random() < 0.5:      # half the reads come from the reverse strand
                read = read.translate(comp)[::-1]
            f.write(f"@{name}_r{r}\n{read}\n+\n{'I' * a.readlen}\n")
    print(f"{name}: {nreads} reads, {len(set(shared + private))} SNPs")
print(f"reference: {a.length} bp -> {a.outdir}/ref.fa")
