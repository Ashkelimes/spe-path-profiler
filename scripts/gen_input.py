#!/usr/bin/env python3
"""Input generator for sample1 / sample2 (deterministic: fixed seed).

sample1 (default):  python3 gen_input.py sample1 -o inputs/sample1_default.txt
   Produces exactly the call frequencies of the course spreadsheet sheet3.xlsx:
   S=148 (main->square) C=99 (main->cube) F=245 (main->f1) G=430 (main->f2, 215 even values).
   --scale k multiplies every count by k (used for the overhead experiments).
sample2:            python3 gen_input.py sample2 -n 200 -o inputs/sample2_n200.txt
"""
import argparse, random

p = argparse.ArgumentParser()
p.add_argument("sample", choices=["sample1", "sample2"])
p.add_argument("-o", "--out", required=True)
p.add_argument("--scale", type=int, default=1)
p.add_argument("-n", type=int, default=200)
p.add_argument("--seed", type=int, default=1234)
a = p.parse_args()
rnd = random.Random(a.seed)

with open(a.out, "w", encoding="utf-8", newline="\n") as f:
    if a.sample == "sample1":
        k = a.scale
        lines = ["S %d" % rnd.randint(1, 99) for _ in range(148 * k)]
        lines += ["C %d" % rnd.randint(1, 99) for _ in range(99 * k)]
        lines += ["F %d" % rnd.randint(1, 99) for _ in range(245 * k)]
        evens = ["G %d" % (2 * rnd.randint(1, 49)) for _ in range(215 * k)]
        odds = ["G %d" % (2 * rnd.randint(0, 49) + 1) for _ in range(215 * k)]
        lines += evens + odds
        rnd.shuffle(lines)
        f.write("\n".join(lines) + "\n")
    else:
        f.write("%d\n" % a.n)
        f.write(" ".join("%.3f" % rnd.uniform(0, 1000) for _ in range(a.n)) + "\n")
