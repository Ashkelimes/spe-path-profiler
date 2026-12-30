#!/usr/bin/env bash
# Idea 1 demo: instrument + build, run the samples, analyse.  Usage: bash scripts/run_demo.sh
set -euo pipefail
cd "$(dirname "$0")/.."
make -s all
python3 scripts/gen_input.py sample1 -o inputs/sample1_default.txt
python3 scripts/gen_input.py sample2 -n 200 -o inputs/sample2_n200.txt
rm -rf outputs/sample*; mkdir -p outputs
run() {   # name binary args...
  local name=$1 bin=$2; shift 2
  SPE_OUT_DIR=outputs/$name ./build/$bin "$@" > outputs/$name.stdout.txt
  python3 tool/analyze.py outputs/$name || echo "(analysis charts need: pip install matplotlib openpyxl)"
}
run sample1 sample1_instr inputs/sample1_default.txt
run sample2 sample2_instr inputs/sample2_n200.txt
