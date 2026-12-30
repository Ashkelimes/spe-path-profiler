#!/usr/bin/env python3
"""
instrument.py - source-to-source instrumenter (Idea 1).

Inserts a probe  `SPE_PROBE();`  as the FIRST statement inside every function body of
the given C files, so the instrumentation code lives *inside the functions*.  The probe
(see runtime/spe_rt.h) logs the call/return events and builds the path profile when the
program runs.

It also analyses the source statically (which defined function calls which) and writes
the list of all static call paths (root -> leaf) into  spe_static_paths.c  so that paths
that were never executed are reported with frequency 0, like sheet3.xlsx does.

usage: instrument.py a.c [b.c ...] -o outdir [--exclude fn ...]
"""
import argparse, os, re, sys

KEYWORDS = {"if", "while", "for", "switch", "return", "sizeof", "else", "do", "case"}


def scan(src):
    """Return tokens (kind, text, start, end); skips comments, strings and #directives."""
    toks, i, n, bol = [], 0, len(src), True
    while i < n:
        c = src[i]
        if c == "\n":
            bol = True; i += 1; continue
        if c in " \t\r\f\v":
            i += 1; continue
        if bol and c == "#":                       # preprocessor line (with \ continuation)
            while i < n and src[i] != "\n":
                if src[i] == "\\" and src[i + 1:i + 2] == "\n":
                    i += 2; continue
                if src[i] == "\\" and src[i + 1:i + 3] == "\r\n":
                    i += 3; continue
                i += 1
            continue
        bol = False
        if src.startswith("//", i):
            while i < n and src[i] != "\n": i += 1
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2); i = n if j < 0 else j + 2
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            toks.append(("str", src[i:j + 1], i, j + 1)); i = j + 1
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"): j += 1
            toks.append(("id", src[i:j], i, j)); i = j
        elif c.isdigit():
            j = i
            while j < n and (src[j].isalnum() or src[j] in "._"): j += 1
            toks.append(("num", src[i:j], i, j)); i = j
        else:
            toks.append(("p", c, i, i + 1)); i += 1
    return toks


def find_functions(toks):
    """Function definitions = '{' at brace depth 0 whose previous token is ')'.
    Returns [(name, index_of_open_brace, index_of_close_brace)]."""
    funcs, depth, i = [], 0, 0
    while i < len(toks):
        t = toks[i][1]
        if toks[i][0] != "p":
            i += 1; continue
        if t == "{" and depth == 0:
            name = None
            if i > 0 and toks[i - 1][1] == ")":
                j, pd = i - 1, 0
                while j >= 0:                       # walk back to the matching '('
                    if toks[j][1] == ")": pd += 1
                    elif toks[j][1] == "(":
                        pd -= 1
                        if pd == 0: break
                    j -= 1
                if j > 0 and toks[j - 1][0] == "id" and toks[j - 1][1] not in KEYWORDS:
                    name = toks[j - 1][1]
            k, d = i, 0                              # find the matching '}'
            while k < len(toks):
                if toks[k][1] == "{": d += 1
                elif toks[k][1] == "}":
                    d -= 1
                    if d == 0: break
                k += 1
            if name: funcs.append((name, i, k))
            i = k + 1; continue
        i += 1
    return funcs


def static_paths(callees, root):
    """All root->leaf call paths (DFS, source order). A repeated function (recursion) cuts the path."""
    out = []
    def dfs(path):
        nxt = [c for c in callees.get(path[-1], [])]
        if not nxt:
            out.append(path); return
        for c in nxt:
            if c in path:                            # recursion: out of scope -> stop here
                out.append(path + [c + "(rec)"]); continue
            dfs(path + [c])
    dfs([root])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("-o", "--outdir", required=True)
    ap.add_argument("--exclude", nargs="*", default=[], help="functions that get no probe")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    parsed = {}
    for fn in a.files:
        with open(fn, encoding="utf-8", errors="replace", newline="") as f:
            src = f.read()
        toks = scan(src)
        parsed[fn] = (src, toks, find_functions(toks))
    defined = [name for (_, _, fs) in parsed.values() for (name, _, _) in fs]

    callees = {name: [] for name in defined}          # static call graph, call order, no duplicates
    for (_, toks, fs) in parsed.values():
        for (name, o, c) in fs:
            for k in range(o + 1, c):
                if toks[k][0] == "id" and toks[k][1] in callees and k + 1 < len(toks) and toks[k + 1][1] == "(":
                    if toks[k - 1][1] not in (".",) and toks[k][1] not in callees[name]:
                        callees[name].append(toks[k][1])

    nprobes = 0
    for fn, (src, toks, fs) in parsed.items():
        edits = [(toks[o][3], name) for (name, o, c) in fs if name not in a.exclude]
        out, last = [], 0
        for pos, name in edits:                       # insert right after the '{'
            out.append(src[last:pos]); out.append(" SPE_PROBE();"); last = pos; nprobes += 1
        out.append(src[last:])
        body = "".join(out)
        header = '#include "spe_rt.h"\n#line 1 "%s"\n' % os.path.basename(fn).replace("\\", "/")
        with open(os.path.join(a.outdir, os.path.basename(fn)), "w", encoding="utf-8", newline="\n") as f:
            f.write(header + body)

    roots = ["main"] if "main" in callees else [d for d in defined if not any(d in v for v in callees.values())]
    paths = []
    for r in roots: paths += static_paths(callees, r)
    paths.sort(key=lambda p: (p[-1], len(p), p))      # grouped by leaf like sheet3

    with open(os.path.join(a.outdir, "spe_static_paths.c"), "w", encoding="utf-8", newline="\n") as f:
        f.write("/* generated by instrument.py: static root->leaf call paths */\n")
        f.write("const char *const spe_static_paths[] = {\n")
        for p in paths:
            f.write('    "%s",\n' % ">".join(p))
        f.write("    0\n};\n")
    with open(os.path.join(a.outdir, "static_callgraph.dot"), "w", encoding="utf-8", newline="\n") as f:
        f.write("digraph static_callgraph {\n  rankdir=LR; node [shape=box];\n")
        for caller, cs in callees.items():
            for c in cs: f.write('  "%s" -> "%s";\n' % (caller, c))
        f.write("}\n")
    print("instrumented %d functions in %d file(s); %d static call paths" % (nprobes, len(a.files), len(paths)))
    for i, p in enumerate(paths):
        print("  static path %d: %s" % (i, " calls ".join(p)))


if __name__ == "__main__":
    sys.exit(main())
