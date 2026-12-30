#!/usr/bin/env python3
"""
bench.py - overhead experiment (stdlib only; run in Linux/WSL).

Compares, for sample1 with growing input size (--scale k = 922*k requests, ~2.7 calls each):
   orig      : program compiled normally
   probe-only: instrumented, event log OFF  (Idea 1: path profile + timing kept in memory;
                                             Idea 2: hook functions are called but write nothing)
   full      : instrumented, event log ON   (Idea 1: event_log.txt written at run time;
                                             Idea 2: raw_events.txt written at run time)
   (Idea 2 only) build   : profile_builder.py post-processing time of the 'full' run
Every configuration runs --reps times; the CSV holds each run, plot_bench.py plots the medians.

usage: bench.py [--opt O0|O2] [--scales 1 10 100 500] [--reps 5] [-o results/overhead_O2.csv]
"""
import argparse, os, shutil, statistics, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDEA = 1 if os.path.exists(os.path.join(ROOT, "tool", "instrument.py")) else 2
SRC = os.path.join(ROOT, "samples", "sample1.c")
ap = argparse.ArgumentParser()
ap.add_argument("--opt", default="O2"); ap.add_argument("--reps", type=int, default=5)
ap.add_argument("--scales", type=int, nargs="+", default=[1, 10, 100, 500])
ap.add_argument("-o", "--out", default=None)
a = ap.parse_args()
out = a.out or os.path.join(ROOT, "outputs", "overhead_%s.csv" % a.opt)
B = os.path.join(ROOT, "build", "bench_" + a.opt); shutil.rmtree(B, ignore_errors=True); os.makedirs(B)
os.makedirs(os.path.dirname(out), exist_ok=True)
cc = ["gcc", "-" + a.opt, "-g"]

subprocess.run(cc + ["-o", B + "/orig", SRC], check=True)
if IDEA == 1:
    subprocess.run([sys.executable, ROOT + "/tool/instrument.py", SRC, "-o", B + "/src"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(cc + ["-I" + ROOT + "/runtime", "-o", B + "/instr", B + "/src/sample1.c", B + "/src/spe_static_paths.c",
                         ROOT + "/runtime/spe_rt.c"], check=True)
else:
    subprocess.run(cc + ["-c", "-o", B + "/hook.o", ROOT + "/runtime/spe_hook.c"], check=True)
    subprocess.run(cc + ["-no-pie", "-fno-inline", "-finstrument-functions", "-o", B + "/instr", SRC, B + "/hook.o"], check=True)

rows = [("scale", "requests", "config", "rep", "seconds")]
for k in a.scales:
    inp = os.path.join(B, "in_%d.txt" % k)
    subprocess.run([sys.executable, ROOT + "/scripts/gen_input.py", "sample1", "--scale", str(k), "-o", inp], check=True)
    n = 922 * k
    for rep in range(a.reps):
        for cfg, exe, env in (("orig", "orig", {}), ("probe-only", "instr", {"SPE_EVENTLOG": "0"}), ("full", "instr", {})):
            e = dict(os.environ, SPE_OUT_DIR=B + "/o", **env)
            t = time.perf_counter(); subprocess.run([B + "/" + exe, inp], env=e, stdout=subprocess.DEVNULL); dt = time.perf_counter() - t
            rows.append((k, n, cfg, rep, "%.6f" % dt))
            if cfg == "full" and IDEA == 2:
                t = time.perf_counter()
                subprocess.run([sys.executable, ROOT + "/tool/profile_builder.py", B + "/instr", B + "/o"], check=True, stdout=subprocess.DEVNULL)
                rows.append((k, n, "build(post-process)", rep, "%.6f" % (time.perf_counter() - t)))
    med = {c: statistics.median(float(r[4]) for r in rows[1:] if r[0] == k and r[2] == c) for c in {r[2] for r in rows[1:] if r[0] == k}}
    print("scale %-4d  " % k + "  ".join("%s=%.4fs" % (c, med[c]) for c in sorted(med)) +
          "   slowdown full/orig = %.1fx" % (med["full"] / med["orig"]))
with open(out, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(",".join(map(str, r)) for r in rows) + "\n")
print("wrote", out)
