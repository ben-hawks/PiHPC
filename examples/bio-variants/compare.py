#!/usr/bin/env python3
"""compare.py <datadir> - compare called SNPs (<sample>.vcf) with the planted truth.

Prints precision (how many calls are real) and recall (how many real SNPs were found)."""
import glob
import os
import sys

d = sys.argv[1]
rows, tp_all, fp_all, fn_all = [], 0, 0, 0
for truth in sorted(glob.glob(os.path.join(d, "truth_*.tsv"))):
    name = os.path.basename(truth)[6:-4]
    vcf = os.path.join(d, name + ".vcf")
    want = {tuple(l.split()[:3]) for l in open(truth) if not l.startswith("#")}
    if not os.path.exists(vcf):
        print(f"{name}: MISSING {vcf}")
        fn_all += len(want)
        continue
    got = set()
    for line in open(vcf):
        if line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f[3]) == 1 and len(f[4]) == 1:       # SNPs only
            got.add((f[1], f[3], f[4]))
    tp, fp, fn = len(want & got), len(got - want), len(want - got)
    tp_all, fp_all, fn_all = tp_all + tp, fp_all + fp, fn_all + fn
    rows.append((name, len(want), len(got), tp, fp, fn))

print(f"{'sample':10} {'truth':>6} {'called':>6} {'TP':>5} {'FP':>5} {'FN':>5}")
for r in rows:
    print(f"{r[0]:10} {r[1]:6d} {r[2]:6d} {r[3]:5d} {r[4]:5d} {r[5]:5d}")
prec = tp_all / max(1, tp_all + fp_all)
rec = tp_all / max(1, tp_all + fn_all)
print(f"RESULT samples={len(rows)} precision={prec:.3f} recall={rec:.3f}")
