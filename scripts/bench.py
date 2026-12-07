"""Benchmark ./optimize on the corpus with the example data.

    python3 scripts/bench.py [OPTIMIZER] [--programs DIR ...]

A program may bring its own tables: NAME.schema.json and NAME.data.json next
to NAME.mini are used instead of the example schema and data (as in ./evaluate).

Prints the same per-program table as ./evaluate (src/minivm/report.py):
program, test, runs, original and optimized cycles, original and optimized
execution time, cycles factor and optimizer time. The test column is PASS only
if all three checks hold, else FAIL with the ones that failed:
  struct  the optimized text passes the structural checks (validate.py)
  rows    results match on examples/data.json (same rules as ./evaluate)
  perf    optimized cycles <= original cycles, and the optimizer took <= 1 s
Exits non-zero if any check fails. The full correctness check on many datasets
is ./evaluate; this is the quick loop for measuring a rule.
"""
import argparse
import glob
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from minivm import compare, evaluator, order, report  # noqa: E402
from minivm.evaluator import run_minivm  # noqa: E402
from minivm.validate import static_problems  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("optimizer", nargs="?", default=os.path.join(ROOT, "optimize"))
    p.add_argument("--programs", action="append")
    p.add_argument("--schema", default=os.path.join(ROOT, "examples", "schema.json"))
    p.add_argument("--data", default=os.path.join(ROOT, "examples", "data.json"))
    args = p.parse_args()
    dirs = args.programs or [os.path.join(ROOT, "examples", "programs"),
                             os.path.join(ROOT, "tests", "programs")]
    progs = [f for d in dirs for f in sorted(glob.glob(os.path.join(d, "*.mini")))]
    tmp = tempfile.mkdtemp(prefix="minivm-bench-")
    evaluator.VM = vm = evaluator._direct_binary()
    rows_out, failures = [], 0
    for path in progs:
        name = os.path.basename(path)[:-5]
        base = path[:-5]
        schema = base + ".schema.json" if os.path.exists(base + ".schema.json") else args.schema
        data = base + ".data.json" if os.path.exists(base + ".data.json") else args.data
        row = report.Row(name)
        rows_out.append(row)
        text = Path(path).read_text()
        t0 = time.monotonic()
        r = subprocess.run([args.optimizer, path, schema], capture_output=True, text=True)
        secs = time.monotonic() - t0
        row.optimizer_ms = secs * 1000
        opt_text = r.stdout
        info = order.instrument(text)
        struct = r.returncode == 0 and not static_problems(opt_text, info.ncols)
        opt_path = os.path.join(tmp, name + ".mini")
        with open(opt_path, "w") as f:
            f.write(opt_text)
        inst_path = os.path.join(tmp, name + ".inst.mini")
        with open(inst_path, "w") as f:
            f.write(info.program)
        orig, _ = run_minivm(path, data)
        inst, _ = run_minivm(inst_path, data)
        opt, err = run_minivm(opt_path, data) if struct else (None, "invalid")
        if orig is None:
            row.status, row.detail, row.skips = "PASS", "original errors; anything goes", 1
            continue
        row.runs = 1
        ranks = [x[info.ncols] for x in inst["rows"]] if info.ordered and inst else None
        rows_ok = opt is not None and compare.compare(
            inst or orig, opt, info.ordered and inst is not None, info.cut, info.ncols, ranks) is None
        row.orig_cycles = orig["cycles"]
        row.opt_cycles = opt["cycles"] if opt else None
        perf = row.opt_cycles is not None and row.opt_cycles <= row.orig_cycles and secs <= 1.0
        failed = [n for n, ok in (("struct", struct), ("rows", rows_ok), ("perf", perf)) if not ok]
        if failed:
            failures += 1
            row.fail(", ".join(failed) + ("" if opt else f": {err[:60]}"))
        else:
            row.status = "PASS"
        row.orig_ms = report.time_minivm(vm, path, data)
        if opt is not None:
            row.opt_ms = report.time_minivm(vm, opt_path, data)
    print(report.render(rows_out, title="bench: results per program (example data)"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
