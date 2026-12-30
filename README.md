# Idea 1 - Source-level instrumentation (probes inside every function)

`tool/instrument.py` rewrites C source files so that **every function body starts with `SPE_PROBE();`**.
When the program runs, the runtime (`runtime/spe_rt.c`) writes the **event log** (who called whom) and the **path profile**
(`main calls f1 calls square  245`, same format as the course spreadsheet `sheet3.xlsx`, never-executed paths = 0).

* instrumentation lives literally inside the functions; a GCC `cleanup` attribute guarantees the exit event on every `return`
* path profile, calling-context tree (inclusive / exclusive time) and the event log are produced **by the program itself** - nothing to post-process
* static call paths are extracted at instrumentation time, so unexecuted paths are reported with frequency 0
* limits: C only (GCC/Clang), tokenizer-based parser, recursion/OO/threads out of scope (bounded stack, clean error)

## Requirements
Linux or WSL (Ubuntu): `gcc make python3`. Optional: `graphviz`, and `pip install matplotlib openpyxl reportlab` (charts, xlsx, PDF).

## Replicate
```bash
git clone https://github.com/Ashkelimes/spe-path-profiler && cd spe-path-profiler
sudo apt install gcc make python3 python3-venv graphviz
python3 -m venv .venv && . .venv/bin/activate      # Ubuntu 24.04 blocks a system-wide pip install
pip install matplotlib openpyxl reportlab          # charts, xlsx, PDF
bash scripts/run_demo.sh            # make, generate inputs, run sample1/sample2, write outputs/ + analysis
python3 scripts/bench.py --opt O2   # overhead experiment -> outputs/overhead_O2.csv   (also --opt O0)
python3 scripts/plot_bench.py outputs/overhead_O2.csv outputs/overhead_O2.png
python3 scripts/build_report.py     # report/Report_Idea1.pdf
```
**Timing note.** These timings were taken with the project on a Windows drive under WSL2 (/mnt/...). On a native Linux filesystem the uninstrumented run is about 10x faster at the largest input, so the same test showed about 11x for full logging (0.38 s against 0.033 s at 461,000 requests).

Instrument your own program:
```bash
python3 tool/instrument.py my.c other.c -o build/my_src          # also writes spe_static_paths.c
gcc -Iruntime -o my_instr build/my_src/*.c runtime/spe_rt.c -lm
SPE_OUT_DIR=out ./my_instr args...      # SPE_EVENTLOG=0 disables the event log (profile only)
python3 tool/analyze.py out
```

## Layout
| path | content |
|---|---|
| `tool/instrument.py` | source-to-source instrumenter + static call-path extraction |
| `runtime/spe_rt.[ch]` | probe macro, shadow stack, calling-context tree, writers |
| `tool/analyze.py` | validation (event log vs profile), sheet3-style tables, call graph, charts, xlsx |
| `samples/` | sample1.c (sheet3 program), sample2.c |
| `scripts/` | `gen_input.py` (input generator), `run_demo.sh`, `bench.py`, `plot_bench.py`, `build_report.py` |
| `inputs/` | `sample1_default.txt` (922 requests = the sheet3 frequencies), `sample2_n200.txt` |
| `outputs/sampleN/` | `event_log.txt`, `path_profile.txt`, `cct.txt`, `call_edges.txt`, `function_times.txt`, `analysis/` |
| `report/Report_Idea1.pdf` | the report with the running example |

Output files: see the header comment of `runtime/spe_rt.c`. Environment variables: `SPE_OUT_DIR`, `SPE_EVENTLOG=0|1`.
