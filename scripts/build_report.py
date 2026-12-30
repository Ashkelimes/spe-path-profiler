#!/usr/bin/env python3
"""build_report.py - generates report/Report_IdeaN.pdf from the files in outputs/ (needs reportlab).
usage: python build_report.py   (run inside an idea folder: python scripts/build_report.py)"""
import csv, os, statistics, sys
from collections import defaultdict
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDEA = 1 if os.path.exists(os.path.join(ROOT, "tool", "instrument.py")) else 2
REPO = os.environ.get("REPO_URL", "https://github.com/Ashkelimes/spe-path-profiler")
O = lambda *p: os.path.join(ROOT, "outputs", *p)
rd = lambda p, n=None: "".join(open(p, encoding="utf-8").readlines()[:n]).rstrip()
ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=15, spaceBefore=10)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12, spaceBefore=8)
B = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13)
C = ParagraphStyle("c", fontName="Courier", fontSize=7.4, leading=9, backColor=colors.HexColor("#f3f3f3"), borderPadding=3)
CAP = ParagraphStyle("cap", parent=B, fontSize=8.5, textColor=colors.HexColor("#444444"), alignment=1)
story = []
P = lambda t, s=B: story.append(Paragraph(t, s))
CODE = lambda t: (story.append(Preformatted(t.expandtabs(10), C)), story.append(Spacer(1, 6)))
def IMG(path, w=17):
    if os.path.exists(path):
        from reportlab.lib.utils import ImageReader
        iw, ih = ImageReader(path).getSize(); story.append(Image(path, w * cm, w * cm * ih / iw))
CELL = ParagraphStyle("cell", parent=B, fontSize=8, leading=10)
def TAB(rows, widths=None):
    rows = [[Paragraph(str(c), CELL) if isinstance(c, str) and len(c) > 22 else c for c in r] for r in rows]
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dde6f2")),
                           ("GRID", (0, 0), (-1, -1), .4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(t); story.append(Spacer(1, 6))

name = "Idea 1 - Source-level instrumentation (probes inside every function)" if IDEA == 1 else \
       "Idea 2 - Compiler-inserted hooks (-finstrument-functions) + offline profile builder"
P("Software Performance Evaluation - Major Assignment (Fall 2026)", ss["Title"])
P("<b>%s</b>" % name, B)
P("Team: Islam Elsheikh (23P0434), Malak Ahmed (23P0336) &nbsp;|&nbsp; Course: CSE433 / CSE423 &nbsp;|&nbsp; Dr. Islam El-Maddah", B)
P("Repository (code, scripts, inputs, outputs, replication instructions): <b>%s</b>" % REPO, B)

P("1. Task and how this design answers it", H1)
TAB([["Requirement", "How it is met"],
     ["1. Instrumentation code added inside the functions; run -> path profile in a text file",
      ("tool/instrument.py inserts <i>SPE_PROBE();</i> as the first statement of every function body; at exit the runtime writes path_profile.txt." if IDEA == 1 else
       "gcc -finstrument-functions makes the compiler call __cyg_profile_func_enter/exit inside every function; profile_builder.py turns the raw records into path_profile.txt. (No source line is edited - the instrumentation is inserted by the compiler.)")],
     ["2. Event log: which function called which", "event_log.txt: one 'start f' / 'end f' line per event with caller, depth and timestamp" + ("" if IDEA == 1 else ", plus the call-site source line (addr2line)") + "."],
     ["Test with simple C programs; ignore recursion / OO", "sample1.c (the sheet3 program), sample2.c (12 functions, depth 4)" + (". " if IDEA == 1 else ", sample3.cpp (C++ names, bonus). ") + ("Recursion is out of scope: the shadow stack is bounded (depth 2048) and a deeper run stops with an error." if IDEA == 1 else "Recursion is out of scope: the static path list cuts a path at a repeated function.")],
     ["Extras asked for in sheet3's margin notes", "Calling-context tree with inclusive and exclusive time, aggregated visualisation (heat-map, call graph), xlsx export in sheet3 layout."]],
    [5.2 * cm, 12 * cm])

P("2. Design", H1)
if IDEA == 1:
    P("<b>Pipeline.</b> original.c &rarr; <i>instrument.py</i> (tokenises the C source, finds every function definition, inserts the probe, "
      "extracts the static call graph and writes all root-to-leaf call paths to spe_static_paths.c) &rarr; gcc + <i>spe_rt.c</i> &rarr; run with an input file &rarr; "
      "event_log.txt, path_profile.txt, cct.txt, call_edges.txt, function_times.txt &rarr; <i>analyze.py</i> (validation, tables, charts, xlsx).")
    P("<b>The probe.</b> The macro declares a guard variable with GCC's <i>cleanup</i> attribute. The cleanup handler runs when the function returns "
      "through <u>any</u> return statement, so enter/exit are always paired without rewriting return statements:")
    CODE("""/* before */                         /* after (instrument.py output) */
long f2(long v)                       long f2(long v)
{                                     { SPE_PROBE();
    long r = cube(v);                     long r = cube(v);
    if (v % 2 == 0) r += square(v);       if (v % 2 == 0) r += square(v);
    return r;                             return r;     /* spe_leave() runs automatically */
}                                     }
#define SPE_PROBE() static int _spe_fid = -1; \\
   spe_guard_t _spe_guard __attribute__((cleanup(spe_leave), unused)); spe_enter(&_spe_fid, __func__)""")
    P("<b>Runtime data.</b> A bounded shadow call stack and a calling-context tree (one node per distinct call path: count, inclusive ns, exclusive ns = inclusive - children). "
      "The path profile is read from the tree, so no per-path ID arithmetic is needed. The line numbers of the source are preserved by a <i>#line</i> directive.")
else:
    P("<b>Pipeline.</b> program compiled with <i>gcc -finstrument-functions -no-pie -fno-inline -g</i> + <i>spe_hook.c</i> &rarr; run: hooks append "
      "'E fn call_site t' / 'X fn t' to raw_events.txt &rarr; <i>profile_builder.py</i> resolves addresses with <i>nm -C -l</i>, call-site lines with <i>addr2line</i>, "
      "and builds the static call graph by reading the direct <i>call</i> instructions with <i>objdump -d</i> &rarr; event_log.txt, path_profile.txt, cct.txt &rarr; <i>analyze.py</i>.")
    P("<b>The hook</b> (runtime/spe_hook.c) is compiled <u>without</u> instrumentation and only appends a record:")
    CODE("""void __attribute__((no_instrument_function)) __cyg_profile_func_enter(void *fn, void *call_site)
{ if (raw) fprintf(raw, "E %lx %lx %lld\\n", (unsigned long)fn, (unsigned long)call_site, now_ns() - t_base); }""")
    P("<b>Trade-off.</b> Nothing is inserted into the source text (the compiler inserts the calls), which is why it also works for C++ and for code we cannot edit; "
      "the price is that all analysis is offline and the binary must be non-PIE with inlining disabled so every call stays visible.")

P("3. Running example (sample1.c, the program behind sheet3.xlsx)", H1)
P("Input generator: <i>python3 scripts/gen_input.py sample1 -o inputs/sample1_default.txt</i> creates 922 requests: 148 x square, 99 x cube, 245 x f1, 430 x f2 (215 with an even value). "
  "Calls: main&rarr;{square,cube,f1,f2}, f1&rarr;{square,cube,(clamp if v&gt;1000)}, f2&rarr;{cube, square if v even}.")
P("<b>path_profile.txt</b> (format of sheet3's 'path analysis' sheet; frequency 0 = a static path that never ran):", B)
CODE(rd(O("sample1", "path_profile.txt")))
TAB([["sheet3.xlsx", "path 0..6 frequencies", "this tool"],
     ["main calls square", "148", "148"], ["main calls f1 calls square", "245", "245"], ["main calls f2 calls square", "215", "215"],
     ["main calls cube", "99", "99"], ["main calls f1 calls cube", "245", "245"], ["main calls f2 calls cube", "430", "430"]], [7 * cm, 4 * cm, 3 * cm])
P("<b>event_log.txt</b> (first lines) - 'start/end function, caller, depth, time in ns, duration, " + ("" if IDEA == 1 else "call-site, ") + "...':", B)
CODE(rd(O("sample1", "event_log.txt"), 14))
P("<b>cct.txt</b> - calling-context tree with inclusive/exclusive time (microseconds):", B)
CODE(rd(O("sample1", "cct.txt")))
P("<b>Validation.</b> analyze.py replays the event log, recomputes every path count and compares it with path_profile.txt:", B)
CODE(rd(O("sample1", "analysis", "validation.txt")))
P("<b>sheet3-style per-path table and pivot</b> (analysis/path_edge_table.txt, excerpt):", B)
CODE(rd(O("sample1", "analysis", "path_edge_table.txt"), 30))
IMG(O("sample1", "analysis", "charts.png")); P("Fig. 1 - aggregated view of the event log: caller x callee heat-map, inclusive vs exclusive time, hottest call paths.", CAP)
IMG(O("sample1", "analysis", "callgraph.png"), 12); P("Fig. 2 - weighted call graph (edge label = number of calls).", CAP)
P("<b>sample2.c</b> (12 functions, depth 4) - path profile:", B)
CODE(rd(O("sample2", "path_profile.txt")))
if IDEA == 2:
    P("<b>sample3.cpp</b> (C++ symbol names are demangled by nm -C):", B); CODE(rd(O("sample3", "path_profile.txt")))

P("4. Performance evaluation: cost of instrumentation", H1)
P("scripts/bench.py runs sample1 with 1x, 10x, 100x and 500x the default input (922 to 461,000 requests, up to ~1.2 million instrumented calls), 5 repetitions each, "
  "uninstrumented vs. <i>probe-only</i> (event log off) vs. <i>full</i> (event log on)" + (", and times the profile_builder post-processing" if IDEA == 2 else "") + ".")
for opt in ("O2", "O0"):
    p = O("overhead_%s.csv" % opt)
    if not os.path.exists(p): continue
    d = defaultdict(list)
    for r in csv.DictReader(open(p, encoding="utf-8")): d[(r["config"], int(r["requests"]))].append(float(r["seconds"]))
    ns = sorted({n for _, n in d}); cf = [c for c in ("orig", "probe-only", "full", "build(post-process)") if (c, ns[0]) in d]
    rows = [["requests"] + ["%s (s)" % c for c in cf] + ["slowdown full"]]
    for n in ns:
        m = {c: statistics.median(d[(c, n)]) for c in cf}
        rows.append([n] + ["%.4f" % m[c] for c in cf] + ["%.1fx" % (m["full"] / m["orig"])])
    P("<b>-%s</b> (median of 5 runs):" % opt, B); TAB(rows)
IMG(O("overhead_O2.png"), 15); P("Fig. 3 - overhead at -O2.", CAP)
P("<b>Reading the numbers.</b> Time grows linearly with the input for every configuration, so the overhead is a constant cost per call (" + ("about 45 ns per call for the in-memory probe at -O2, plus the cost of formatting and writing the log lines" if IDEA == 1 else "the empty hook is almost free; the cost is formatting and writing one raw record per event") + "). sample1's functions are tiny, so the relative slowdown here is close to the worst case; for functions that do real work the percentage drops. "
  "The slowdown includes the program's own input parsing (fscanf), which is not instrumented." +
  (" For Idea 2 the post-processing is a separate, offline cost that grows with the log size (python parsing of the raw records)." if IDEA == 2 else
   " For Idea 1 the profile tree is kept in memory, so 'probe-only' gives the full path profile without writing the event log."))

if IDEA == 1:
    P("<b>Where these were measured.</b> These timings were taken with the project on a Windows drive under WSL2 (/mnt/...). On a native Linux filesystem the uninstrumented run is about 10x faster at the largest input, so the same test showed about 11x for full logging (0.38 s against 0.033 s at 461,000 requests).")
P("5. Limitations and next steps", H1)
for t in (["Recursion and object orientation are out of scope: the shadow stack is bounded and recursion deeper than 2048 frames stops with an error message; the static path list cuts a path at a repeated function.",
           "Function pointers and calls through macros are not visible to the static call graph (they still appear in the dynamic profile, flagged 'not in the static call graph').",
           "The tool needs GCC/Clang (cleanup attribute); the C parser is a tokenizer, not a full C front-end: K&amp;R definitions and functions defined inside macros are not detected.",
           "Multi-threaded programs are not supported (single shadow stack)."] if IDEA == 1 else
          ["Recursion and object orientation are out of scope: recursive runs work (stack replay) but the static path list cuts a path at a repeated function; C++ member functions are only a bonus.",
           "Needs a non-PIE binary and -fno-inline so that call instructions and addresses are visible; calls through function pointers or inlined code are missing from the static graph.",
           "Requires GNU binutils (nm, objdump, addr2line); raw records are text, so very long runs produce large files (a binary format would be the next step).",
           "Multi-threaded programs are not supported (one global log, no per-thread stacks)."]):
    P("&bull; " + t)
P("6. How to replicate", H1)
CODE("""git clone %s && cd %s
sudo apt install gcc g++ make python3 binutils graphviz     # (WSL/Ubuntu)
python3 -m venv .venv && . .venv/bin/activate               # needs python3-venv
pip install matplotlib openpyxl reportlab                   # optional: charts, xlsx, this PDF
bash scripts/run_demo.sh                                    # build, run samples, write outputs/
python3 scripts/bench.py --opt O2 && python3 scripts/plot_bench.py outputs/overhead_O2.csv outputs/overhead_O2.png""" %
     (REPO, REPO.rstrip("/").split("/")[-1]))
os.makedirs(os.path.join(ROOT, "report"), exist_ok=True)
out = os.path.join(ROOT, "report", "Report_Idea%d.pdf" % IDEA)
SimpleDocTemplate(out, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                  title="SPE Major Assignment - Idea %d" % IDEA, author="Islam Elsheikh, Malak Ahmed").build(story)
print("wrote", out)
