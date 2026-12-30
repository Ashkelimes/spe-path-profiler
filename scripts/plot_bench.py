#!/usr/bin/env python3
"""plot_bench.py - median time and slowdown per configuration.  usage: plot_bench.py results.csv out.png"""
import csv, statistics, sys
from collections import defaultdict
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
d = defaultdict(list)
for r in csv.DictReader(open(sys.argv[1], encoding="utf-8")): d[(r["config"], int(r["requests"]))].append(float(r["seconds"]))
cfgs = sorted({c for c, _ in d}, key=lambda c: ["orig", "probe-only", "full", "build(post-process)"].index(c))
ns = sorted({n for _, n in d}); fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
for c in cfgs: ax[0].plot(ns, [statistics.median(d[(c, n)]) for n in ns], marker="o", label=c)
ax[0].set_xscale("log"); ax[0].set_yscale("log"); ax[0].set_xlabel("requests (input size)"); ax[0].set_ylabel("median time (s)")
ax[0].set_title("Execution time vs input size"); ax[0].legend(); ax[0].grid(alpha=.3)
for c in cfgs:
    if c in ("orig", "build(post-process)"): continue
    ax[1].plot(ns, [statistics.median(d[(c, n)]) / statistics.median(d[("orig", n)]) for n in ns], marker="o", label=c)
ax[1].set_xscale("log"); ax[1].set_xlabel("requests (input size)"); ax[1].set_ylabel("slowdown vs. uninstrumented (x)")
ax[1].set_title("Instrumentation overhead"); ax[1].legend(); ax[1].grid(alpha=.3)
plt.tight_layout(); plt.savefig(sys.argv[2], dpi=130)
