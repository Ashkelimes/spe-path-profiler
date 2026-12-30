#!/usr/bin/env python3
"""
analyze.py - post-processing of an event log (works for Idea 1 and Idea 2).

Input : <dir>/event_log.txt   (tab separated: event function caller depth time_ns duration_ns)
Output (into <dir>/analysis/):
   validation.txt      path counts recomputed from the event log vs. path_profile.txt  (PASS/FAIL)
   path_edge_table.txt sheet3-style table: path id | caller | callee | frequency + summed pivot
   sequence.txt        indented call trace (who called whom, first N events)
   callgraph.dot/.png  weighted call graph (edge label = frequency)      [png needs graphviz `dot`]
   charts.png          caller x callee heat-map, inclusive/exclusive time, hottest paths [needs matplotlib]
   sheet3_style.xlsx   same two sheets as the course spreadsheet          [needs openpyxl]
Only the Python standard library is required for the text outputs.

usage: analyze.py <outdir> [--trace 60]
"""
import argparse, os, re, shutil, subprocess, sys
from collections import OrderedDict, defaultdict


def read_events(path):
    ev = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            p = line.rstrip("\n").split("\t")
            ev.append((p[0], p[1], p[2], int(p[3]), int(p[4]), p[5] if len(p) > 5 else "-"))
    return ev


def build_cct(events):
    """Replay start/end events -> {path tuple: [count, incl_ns, excl_ns]}; also checks pairing."""
    cct, stack, errors = OrderedDict(), [], []
    for kind, fn, caller, depth, t, dur in events:
        if kind == "start":
            stack.append([fn, t, 0])
            key = tuple(s[0] for s in stack)
            cct.setdefault(key, [0, 0, 0])[0] += 1
        else:
            if not stack or stack[-1][0] != fn:
                errors.append("unbalanced end of %s at t=%d" % (fn, t)); continue
            f, t0, child = stack.pop()
            d = t - t0
            rec = cct[tuple([s[0] for s in stack] + [f])]
            rec[1] += d; rec[2] += d - child
            if stack: stack[-1][2] += d
    if stack: errors.append("%d functions never returned: %s" % (len(stack), [s[0] for s in stack]))
    return cct, errors


def read_path_profile(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip(): continue
            m = re.match(r"(\d+)\s+(.+?)\s+(\d+)(\s+\(.*\))?\s*$", line.rstrip("\n"))
            if m: rows.append((int(m.group(1)), tuple(m.group(2).split(" calls ")), int(m.group(3))))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir"); ap.add_argument("--trace", type=int, default=60)
    a = ap.parse_args()
    d = a.outdir; out = os.path.join(d, "analysis"); os.makedirs(out, exist_ok=True)
    W = lambda name, text: open(os.path.join(out, name), "w", encoding="utf-8", newline="\n").write(text)

    events = read_events(os.path.join(d, "event_log.txt"))
    cct, errors = build_cct(events)
    rows = read_path_profile(os.path.join(d, "path_profile.txt"))

    # ---- validation: leaf-path counts from the event log == counts written by the profiler
    lines, bad = ["Validation of path_profile.txt against event_log.txt", ""], 0
    for pid, path, freq in rows:
        got = cct.get(path, [0])[0]
        ok = got == freq; bad += not ok
        lines.append("%s path %-3d %-45s profile=%-7d event_log=%-7d" % ("PASS" if ok else "FAIL", pid, " calls ".join(path), freq, got))
    lines.append("pairing: " + ("all start/end events balanced" if not errors else "; ".join(errors)))
    lines.append("RESULT: " + ("PASS" if not bad and not errors else "FAIL"))
    W("validation.txt", "\n".join(lines) + "\n"); print("\n".join(lines[-3:]))

    # ---- sheet3-style per-path caller/callee table and pivot
    t = ["path id\tcaller\tcallee\tfrequency"]; pivot = defaultdict(int); pivot_c = defaultdict(int)
    for pid, path, freq in rows:
        for c, e in zip(path, path[1:]):
            t.append("%d\t%s\t%s\t%d" % (pid, c, e, freq))
            pivot[(c, e)] += freq
    t += ["", "pivot: sum of frequency by caller (rows) and callee (columns)"]
    callees = sorted({e for (_, e) in pivot}); callers = sorted({c for (c, _) in pivot})
    t.append("caller\t" + "\t".join(callees) + "\tTotal")
    for c in callers:
        v = [pivot.get((c, e), 0) for e in callees]; t.append("%s\t%s\t%d" % (c, "\t".join(map(str, v)), sum(v)))
    t.append("Grand Total\t" + "\t".join(str(sum(pivot.get((c, e), 0) for c in callers)) for e in callees) + "\t%d" % sum(pivot.values()))
    t += ["", "note: the per-path table repeats an edge once per path it lies on (as in sheet3);",
          "call_edges.txt holds the true number of calls per edge."]
    W("path_edge_table.txt", "\n".join(t) + "\n")

    # ---- call trace
    seq = ["# first %d events: indentation = call depth" % a.trace]
    for kind, fn, caller, depth, tm, dur in events[: a.trace]:
        seq.append("%s%s %s%s" % ("  " * depth, kind, fn, "" if kind == "end" else "   (called by %s)" % caller))
    W("sequence.txt", "\n".join(seq) + "\n")

    # ---- edges (true) and per-function times from the CCT
    edges = defaultdict(int); ft = defaultdict(lambda: [0, 0, 0])
    for p, (cnt, inc, exc) in cct.items():
        if len(p) > 1: edges[(p[-2], p[-1])] += cnt
        ft[p[-1]][0] += cnt; ft[p[-1]][1] += inc; ft[p[-1]][2] += exc
    dot = ["digraph callgraph {", "  rankdir=LR; node [shape=box, style=rounded];"]
    for f, (c, i, e) in ft.items():
        dot.append('  "%s" [label="%s\\n%d calls\\nincl %.1f us\\nexcl %.1f us"];' % (f, f, c, i / 1e3, e / 1e3))
    for (c, e), n in edges.items(): dot.append('  "%s" -> "%s" [label="%d"];' % (c, e, n))
    dot.append("}"); W("callgraph.dot", "\n".join(dot) + "\n")
    if shutil.which("dot"):
        subprocess.run(["dot", "-Tpng", os.path.join(out, "callgraph.dot"), "-o", os.path.join(out, "callgraph.png")])

    # ---- charts
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        fn = sorted(ft); fig, ax = plt.subplots(1, 3, figsize=(17, 4.8))
        names = sorted({n for e in edges for n in e}); M = [[edges.get((r, c), 0) for c in names] for r in names]
        im = ax[0].imshow(M, cmap="Blues"); ax[0].set_xticks(range(len(names))); ax[0].set_xticklabels(names, rotation=60, ha="right")
        ax[0].set_yticks(range(len(names))); ax[0].set_yticklabels(names); ax[0].set_xlabel("callee"); ax[0].set_ylabel("caller")
        ax[0].set_title("Calls: caller x callee")
        for i, r in enumerate(M):
            for j, v in enumerate(r):
                if v: ax[0].text(j, i, v, ha="center", va="center", fontsize=8, color="black" if v < max(map(max, M)) * .6 else "white")
        x = range(len(fn)); ax[1].bar([i - .2 for i in x], [ft[f][1] / 1e3 for f in fn], .4, label="inclusive")
        ax[1].bar([i + .2 for i in x], [ft[f][2] / 1e3 for f in fn], .4, label="exclusive")
        ax[1].set_xticks(list(x)); ax[1].set_xticklabels(fn, rotation=60, ha="right"); ax[1].set_ylabel("time (us)"); ax[1].set_yscale("log")
        ax[1].set_title("Inclusive vs exclusive time"); ax[1].legend()
        top = sorted(((v[0], " > ".join(k)) for k, v in cct.items() if not any(o[:len(k)] == k and len(o) > len(k) for o in cct)), reverse=True)[:8]
        ax[2].barh([p for _, p in top][::-1], [c for c, _ in top][::-1], color="#4c78a8"); ax[2].set_title("Hottest leaf call paths (frequency)")
        ax[2].tick_params(axis="y", labelsize=8)
        plt.tight_layout(); plt.savefig(os.path.join(out, "charts.png"), dpi=130); plt.close()
    except ImportError:
        print("matplotlib not installed - charts skipped")

    # ---- xlsx in the layout of sheet3.xlsx
    try:
        import openpyxl
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "path analysis"
        ws.append(["raw data", None, None, None, None, "caller", "callee", "frequency"])
        for r, (pid, path, freq) in enumerate(rows):
            e = list(zip(path, path[1:]))
            ws.cell(row=r + 2, column=1, value="%d  %s  %d" % (pid, " calls ".join(path), freq))
        r = 2
        for pid, path, freq in rows:
            for c, e in zip(path, path[1:]):
                ws.cell(row=r, column=6, value=c); ws.cell(row=r, column=7, value=e); ws.cell(row=r, column=8, value=freq); r += 1
        wl = wb.create_sheet("Event_Log")
        for k, (kind, fn_, caller, depth, tm, dur) in enumerate(events, 1):
            wl.append(["%s %s" % (kind, fn_), k, caller, depth, tm])
        wb.save(os.path.join(out, "sheet3_style.xlsx"))
    except ImportError:
        print("openpyxl not installed - xlsx skipped")


if __name__ == "__main__":
    sys.exit(main())
