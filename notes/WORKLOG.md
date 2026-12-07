# Work log

## 2026-12-07: Session 1 (setup)
- Read the one-pager PDF, docs/, and the placeholder `optimize` (`cat "$1"`) and `evaluate` (`exit 0`).
- Baseline cycles on examples/data.json (rows, cycles):
  q0001 4/13766, q0002 7/3617, q0003 12/8562, q0004 1/18442,
  q0005 2/5518, q0006 30/6338, q0007 3/2596, q0008 3/1524.
- Possible optimizations spotted in q0001: filter pushdown, dead-code/unused-column
  removal, redundant `GE qty,1` check (if covered by `check`), sort postponement.
- Decision: Python 3 standard library only, behind sh wrappers. No build step
  and no binaries, and it runs on any reviewer machine.
- Decision: build the evaluator (generate data that satisfies the constraints and
  diff results via bin/minivm) before trying any risky rewrites.
- Decision: the repo excludes bin/ and the PDF because the assignment forbids binaries.
- Created git repo and private GitHub repo.

## Next
1. Parser/printer + dependency graph.
2. Evaluator: data generator + result comparer + mutant optimizers for self-test.
3. Benchmark script over examples/.
4. Optimization passes, safest first.

## 2026-12-07: Session 1 (planning)
- Wrote PLAN.md (moved to docs/PLAN.md): take-home task list (foundations, evaluator first, bench,
  10 optimization passes ordered by risk) plus the few-days/unlimited-compute plan.
- Rewrote docs/PLAN.md: each task now has a deliverable, definition of done and validation tests;
  added global quality gates G1-G6, target repo layout, and tables for the Part 2 tasks.
- Verified bin/minivm on macOS arm64 (wrapper picks minivm-macos-aarch64): README example 26 rows/136 cycles,
  all 8 examples match examples/expected exactly, the error path exits 1, `--schema` works (8 tables).
