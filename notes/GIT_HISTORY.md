# Git history

Generated from `git log` on 2026-12-07 20:01 CST. Regenerate with:

```sh
git log --reverse --stat --format="### %h %ad%n%n%s%n%n%b" --date=format:"%Y-%m-%d %H:%M"
```

Remote: https://github.com/sfc-gh-monicaesquivel/minivm-takehome (private).

## Summary (oldest first)

| # | Commit | Date | Subject | Files | +/- lines |
|---|---|---|---|---|---|
| 1 | `0f31a7f` | 2026-12-07 11:31 | Initial import of MiniVM take-home bundle, plus notes and AI usage log | 39 | +5111 / -0 |
| 2 | `90b3f96` | 2026-12-07 11:40 | Add PLAN.md with task breakdown and few-days roadmap | 4 | +187 / -2 |
| 3 | `403d63e` | 2026-12-07 11:44 | Move PLAN.md into docs/ | 3 | +2 / -2 |
| 4 | `9555ec7` | 2026-12-07 11:49 | Rewrite plan with deliverables, definitions of done and validation tests per task | 3 | +402 / -157 |
| 5 | `e6258c1` | 2026-12-07 12:41 | Log minivm environment check | 1 | +2 / -0 |
| 6 | `54b2479` | 2026-12-07 14:09 | Add evaluator: differential testing on data that satisfies the schema, with order-aware comparison | 27 | +1758 / -3 |
| 7 | `7e377e2` | 2026-12-07 15:28 | Split mutants into one script per mutant, add controls and the missing evaluator scenarios | 34 | +482 / -180 |
| 8 | `592a28a` | 2026-12-07 16:03 | Evaluator: run checks in cheapest-first tiers and stop at the first defect | 5 | +303 / -54 |
| 9 | `9880ea7` | 2026-12-07 17:18 | Add optimizer (dependency model + 4 verified rules) and per-program results table | 25 | +1646 / -102 |
| 10 | `fa21dc1` | 2026-12-07 17:51 | Add constraint-based simplification (D5), filter before sort (D6) and an unseen-schema test program | 12 | +630 / -35 |
| 11 | `e2ca663` | 2026-12-07 18:46 | Add self-join aggregate rewrite, sort elimination and join algorithm choice | 10 | +712 / -25 |
| 12 | `cd70eef` | 2026-12-07 18:47 | Add git history note and restructure AI usage notes for /stats numbers | 4 | +362 / -15 |
| 13 | `e80bcb7` | 2026-12-07 18:54 | Fill in measured AI usage from session file: 27.5 credits, 571k context tokens, 39 requests | 2 | +36 / -18 |
| 14 | `ba8fe22` | 2026-12-07 19:36 | Add validation tests, opcode coverage, run_all_tests.sh and a step-by-step README | 10 | +5000 / -63 |
| 15 | `1d332e9` | 2026-12-07 19:59 | Add first-n/TOPK rule (D9) and foreign-key lookup joins (D13) | 9 | +430 / -51 |
| 16 | `a15e111` | 2026-12-07 20:01 | Keep raw session files out of git (shipped in the zip); document them | 4 | +22 / -3 |

## Details

### 0f31a7f  2026-12-07 11:31

**Initial import of MiniVM take-home bundle, plus notes and AI usage log**




 .gitignore                      |    8 +
 README.md                       |   19 +
 ai-sessions/.gitkeep            |    0
 docs/README.md                  |   46 ++
 docs/cycles.md                  |  110 +++
 docs/instructions/README.md     |  141 ++++
 docs/instructions/arithmetic.md |   87 ++
 docs/instructions/columns.md    |   85 ++
 docs/instructions/dates.md      |   54 ++
 docs/instructions/grouping.md   |  114 +++
 docs/instructions/joins.md      |   40 +
 docs/instructions/logic.md      |  124 +++
 docs/instructions/sorting.md    |   53 ++
 docs/instructions/strings.md    |   89 +++
 docs/language.md                |   80 ++
 docs/running.md                 |  178 +++++
 docs/values.md                  |   76 ++
 evaluate                        |    3 +
 examples/data.json              | 1663 +++++++++++++++++++++++++++++++++++++++
 examples/expected/q0001.json    |   30 +
 examples/expected/q0002.json    |   41 +
 examples/expected/q0003.json    |   66 ++
 examples/expected/q0004.json    |   10 +
 examples/expected/q0005.json    |   14 +
 examples/expected/q0006.json    |  156 ++++
 examples/expected/q0007.json    |   21 +
 examples/expected/q0008.json    |   21 +
 examples/programs/q0001.mini    |   91 +++
 examples/programs/q0002.mini    |   42 +
 examples/programs/q0003.mini    |   35 +
 examples/programs/q0004.mini    |  123 +++
 examples/programs/q0005.mini    |   82 ++
 examples/programs/q0006.mini    |   36 +
 examples/programs/q0007.mini    |   51 ++
 examples/programs/q0008.mini    |   32 +
 examples/schema.json            | 1258 +++++++++++++++++++++++++++++
 notes/AI_USAGE.md               |    8 +
 notes/WORKLOG.md                |   21 +
 optimize                        |    3 +
 39 files changed, 5111 insertions(+)
### 90b3f96  2026-12-07 11:40

**Add PLAN.md with task breakdown and few-days roadmap**




 PLAN.md           | 181 ++++++++++++++++++++++++++++++++++++++++++++++++++++++
 README.md         |   2 +-
 notes/AI_USAGE.md |   2 +-
 notes/WORKLOG.md  |   4 ++
 4 files changed, 187 insertions(+), 2 deletions(-)
### 403d63e  2026-12-07 11:44

**Move PLAN.md into docs/**




 README.md               | 2 +-
 PLAN.md => docs/PLAN.md | 0
 notes/WORKLOG.md        | 2 +-
 3 files changed, 2 insertions(+), 2 deletions(-)
### 9555ec7  2026-12-07 11:49

**Rewrite plan with deliverables, definitions of done and validation tests per task**




 docs/PLAN.md      | 555 +++++++++++++++++++++++++++++++++++++++---------------
 notes/AI_USAGE.md |   2 +-
 notes/WORKLOG.md  |   2 +
 3 files changed, 402 insertions(+), 157 deletions(-)
### e6258c1  2026-12-07 12:41

**Log minivm environment check**




 notes/WORKLOG.md | 2 ++
 1 file changed, 2 insertions(+)
### 54b2479  2026-12-07 14:09

**Add evaluator: differential testing on data that satisfies the schema, with order-aware comparison**

The original program is instrumented with dense sort-rank columns, so row order is enforced
only when SORT/TOPK specifies it (ties may permute). Includes a data generator that satisfies the
constraints, a 12-program extra corpus, 15 broken optimizers (all caught) and unit tests.




 README.md                                |  15 +-
 evaluate                                 |   3 +-
 notes/AI_USAGE.md                        |   3 +-
 notes/WORKLOG.md                         |  49 +++++
 scripts/mutants.sh                       |  29 +++
 src/minivm/__init__.py                   |   1 +
 src/minivm/compare.py                    | 132 +++++++++++++
 src/minivm/datagen.py                    | 306 +++++++++++++++++++++++++++++++
 src/minivm/evaluator.py                  | 293 +++++++++++++++++++++++++++++
 src/minivm/ir.py                         | 157 ++++++++++++++++
 src/minivm/order.py                      | 177 ++++++++++++++++++
 src/minivm/schema.py                     |  29 +++
 tests/mutants/mutate.py                  | 141 ++++++++++++++
 tests/programs/t01_topk.mini             |  10 +
 tests/programs/t02_is_out.mini           |   9 +
 tests/programs/t03_group_sort.mini       |  22 +++
 tests/programs/t04_nljoin_nulleq.mini    |  10 +
 tests/programs/t05_arith.mini            |  23 +++
 tests/programs/t06_strings.mini          |  14 ++
 tests/programs/t07_dates.mini            |  19 ++
 tests/programs/t08_join_filter_late.mini |  31 ++++
 tests/programs/t09_if_fill.mini          |  19 ++
 tests/programs/t10_semi_join.mini        |  17 ++
 tests/programs/t11_topk_group.mini       |  17 ++
 tests/programs/t12_sorted_stable.mini    |  13 ++
 tests/test_datagen.py                    |  58 ++++++
 tests/test_evaluator.py                  | 164 +++++++++++++++++
 27 files changed, 1758 insertions(+), 3 deletions(-)
### 7e377e2  2026-12-07 15:28

**Split mutants into one script per mutant, add controls and the missing evaluator scenarios**

Each tests/mutants/NAME.py reads a program from a file or stdin and prints the mutated version;
scripts/mutants.sh loops over them and reports PASS/FAIL. Adds 7 mutants (hang, data-dependent
error, dedupe, numeric drift, string case, stats overfit, nullable check), 2 controls that must
pass, and corpus programs for the skip path, the stats trap and the nullable check. Updates PLAN B1/B6/G4.




 README.md                              |   8 +-
 docs/PLAN.md                           |  71 ++++++++++++-----
 notes/AI_USAGE.md                      |   1 +
 notes/WORKLOG.md                       |  17 ++++
 scripts/mutants.sh                     |  79 +++++++++++++-----
 tests/mutants/_common.py               | 142 +++++++++++++++++++++++++++++++++
 tests/mutants/crash.py                 |   4 +
 tests/mutants/dedupe.py                |  15 ++++
 tests/mutants/div_zero_on_some_rows.py |  12 +++
 tests/mutants/drop_filter.py           |   4 +
 tests/mutants/drop_last_filter.py      |  15 ++++
 tests/mutants/drop_nullable_check.py   |  13 +++
 tests/mutants/drop_nvl.py              |   4 +
 tests/mutants/drop_output_column.py    |  12 +++
 tests/mutants/drop_sort.py             |   4 +
 tests/mutants/empty.py                 |   4 +
 tests/mutants/garbage.py               |   4 +
 tests/mutants/gt_to_ge.py              |   8 ++
 tests/mutants/hang.py                  |   5 ++
 tests/mutants/inject_error.py          |   4 +
 tests/mutants/is_to_eq.py              |   4 +
 tests/mutants/mutate.py                | 141 --------------------------------
 tests/mutants/nulls_first.py           |   7 ++
 tests/mutants/num_drift.py             |   4 +
 tests/mutants/num_within_tol.py        |   4 +
 tests/mutants/rescale_num.py           |   4 +
 tests/mutants/slow.py                  |   5 ++
 tests/mutants/stats_overfit.py         |  16 ++++
 tests/mutants/swap_join.py             |   5 ++
 tests/mutants/topk_off_by_one.py       |  13 +++
 tests/mutants/upper_strings.py         |   4 +
 tests/programs/t13_div_error.mini      |  10 +++
 tests/programs/t14_stats_trap.mini     |  10 +++
 tests/programs/t15_check_nullable.mini |   9 +++
 34 files changed, 482 insertions(+), 180 deletions(-)
### 592a28a  2026-12-07 16:03

**Evaluator: run checks in cheapest-first tiers and stop at the first defect**

Tiers: optimizer > static > data:real > empty > single > small > nulls > dupes > boundary > wide.
On the first defect, queued checks are cancelled and running optimizer process groups are killed;
static problems are confirmed by minivm before they are reported. Adds flow tests and updates PLAN B5.




 docs/PLAN.md                 |  42 ++++++--
 notes/AI_USAGE.md            |   1 +
 notes/WORKLOG.md             |  16 +++
 src/minivm/evaluator.py      | 227 ++++++++++++++++++++++++++++++++++---------
 tests/test_evaluator_flow.py |  71 ++++++++++++++
 5 files changed, 303 insertions(+), 54 deletions(-)
### 9880ea7  2026-12-07 17:18

**Add optimizer (dependency model + 4 verified rules) and per-program results table**

Optimizer: SSA dependency model, pass pipeline that validates structure after every pass, predictive
time budget, and fallback to the original. Rules: dead-code elimination, common-subexpression
elimination, gather folding and sinking element-wise work past gathers (geo-mean 1.19x, q0001 3.05x),
each checked with unit tests, ./evaluate (0 defects) and the bench. Adds scripts/bench.py,
scripts/profile.py and a shared results table (test, cycles, run times, factor) for evaluate and bench.
Fixes unclosed-file ResourceWarnings in tests and scripts.




 README.md                        |  10 +-
 docs/PLAN.md                     | 150 ++++++++++-------
 notes/AI_USAGE.md                |   2 +
 notes/WORKLOG.md                 |  68 ++++++++
 optimize                         |   3 +-
 scripts/bench.py                 |  89 ++++++++++
 scripts/profile.py               |  54 +++++++
 src/minivm/cost.py               |  81 ++++++++++
 src/minivm/deps.py               | 177 ++++++++++++++++++++
 src/minivm/evaluator.py          |  72 +++++----
 src/minivm/ir.py                 |   8 +
 src/minivm/opcodes.py            |  30 ++++
 src/minivm/optimizer.py          |  91 +++++++++++
 src/minivm/passes/__init__.py    |  24 +++
 src/minivm/passes/cse.py         |  60 +++++++
 src/minivm/passes/dce.py         |  14 ++
 src/minivm/passes/gather_fold.py |  70 ++++++++
 src/minivm/passes/sink.py        |  89 ++++++++++
 src/minivm/report.py             | 109 +++++++++++++
 src/minivm/sizes.py              | 108 +++++++++++++
 src/minivm/types.py              |  46 ++++++
 src/minivm/validate.py           |  36 +++++
 tests/test_datagen.py            |   3 +-
 tests/test_evaluator.py          |  13 +-
 tests/test_optimizer.py          | 341 +++++++++++++++++++++++++++++++++++++++
 25 files changed, 1646 insertions(+), 102 deletions(-)
### fa21dc1  2026-12-07 17:51

**Add constraint-based simplification (D5), filter before sort (D6) and an unseen-schema test program**

D5 uses facts that hold on any data with the schema (value origin, row space): a sort the sorted
constraint already guarantees becomes IOTA, filters implied by check + not_null and NVL on not_null
columns are dropped. D6 filters before a stable sort. Geo-mean 1.19x -> 1.29x (q0001 4.15x, q0007 3.92x).
u01_emp_dept runs on a schema other than the example's (1.52x, 0 defects); bench supports per-program
schema/data files. Evaluator: 0 defects over 4,205 runs; mutants 25/25; all unit tests pass.




 docs/PLAN.md                            |  71 +++++++++------
 notes/AI_USAGE.md                       |   1 +
 notes/WORKLOG.md                        |  27 ++++++
 scripts/bench.py                        |  18 ++--
 src/minivm/facts.py                     |  76 ++++++++++++++++
 src/minivm/passes/__init__.py           |   5 +-
 src/minivm/passes/constraints.py        | 138 +++++++++++++++++++++++++++++
 src/minivm/passes/filter_sort.py        | 152 ++++++++++++++++++++++++++++++++
 tests/programs/u01_emp_dept.data.json   |   7 ++
 tests/programs/u01_emp_dept.mini        |  32 +++++++
 tests/programs/u01_emp_dept.schema.json |   1 +
 tests/test_optimizer.py                 | 137 ++++++++++++++++++++++++++++
 12 files changed, 630 insertions(+), 35 deletions(-)
### e2ca663  2026-12-07 18:46

**Add self-join aggregate rewrite, sort elimination and join algorithm choice**

Self-join aggregate -> group aggregate (NULL keys handled for both HJOIN and HJOIN NULLEQ), q0006 2.94x.
Sort elimination when the order analysis shows a sort doesn't determine the output and only
order-insensitive steps follow it, q0004 1.73x. NLJOIN <-> HJOIN by estimated cost (same results and
errors per the docs), t04 1.13x, q0001 4.41x. Geo-mean over 25 programs 1.29x -> 1.42x.
All suites green: 84 unit tests, ./evaluate 0 defects over 4,381 runs, mutants 25/25.




 docs/PLAN.md                         |  95 ++++++++++++++---
 notes/AI_USAGE.md                    |   3 +
 notes/WORKLOG.md                     |  42 ++++++++
 src/minivm/order.py                  |  27 ++---
 src/minivm/passes/__init__.py        |   7 +-
 src/minivm/passes/join_choice.py     |  50 +++++++++
 src/minivm/passes/selfjoin_agg.py    | 163 +++++++++++++++++++++++++++++
 src/minivm/passes/sort_elim.py       | 126 ++++++++++++++++++++++
 tests/programs/t16_selfjoin_sum.mini |  28 +++++
 tests/test_optimizer.py              | 196 +++++++++++++++++++++++++++++++++++
 10 files changed, 712 insertions(+), 25 deletions(-)
### cd70eef  2026-12-07 18:47

**Add git history note and restructure AI usage notes for /stats numbers**




 README.md            |   3 +-
 notes/AI_USAGE.md    |  57 +++++++---
 notes/GIT_HISTORY.md | 311 +++++++++++++++++++++++++++++++++++++++++++++++++++
 notes/WORKLOG.md     |   6 +
 4 files changed, 362 insertions(+), 15 deletions(-)
### e80bcb7  2026-12-07 18:54

**Fill in measured AI usage from session file: 27.5 credits, 571k context tokens, 39 requests**




 notes/AI_USAGE.md | 42 ++++++++++++++++++++++++------------------
 notes/WORKLOG.md  | 12 ++++++++++++
 2 files changed, 36 insertions(+), 18 deletions(-)
### ba8fe22  2026-12-07 19:36

**Add validation tests, opcode coverage, run_all_tests.sh and a step-by-step README**

tests/test_validation.py: optimized examples match examples/expected exactly (G2), opcode table matches
the docs index (A4), every opcode used by the corpus (B1, new t17_gid_ne for GID/NE), cost formulas
equal minivm's cycles (D10). scripts/run_all_tests.sh runs unit tests, bench, evaluator and mutants;
scripts/coverage.py reports opcode use; --programs accepts single files. README rewritten with real
outputs; PLAN script/test references fixed and the 1.5x target relabeled as self-chosen.
Full suite: 92 unit tests, 26 programs PASS, ./evaluate 0 defects over 4,557 runs, mutants 25/25.




 README.md                                          |  311 +-
 .../FDE-Take-Home-Assignment-Breakdown.chat.md     | 4397 ++++++++++++++++++++
 docs/PLAN.md                                       |   53 +-
 notes/WORKLOG.md                                   |   26 +
 scripts/bench.py                                   |    4 +-
 scripts/coverage.py                                |   40 +
 scripts/run_all_tests.sh                           |   45 +
 src/minivm/evaluator.py                            |   24 +-
 tests/programs/t17_gid_ne.mini                     |   18 +
 tests/test_validation.py                           |  145 +
 10 files changed, 5000 insertions(+), 63 deletions(-)
### 1d332e9  2026-12-07 19:59

**Add first-n/TOPK rule (D9) and foreign-key lookup joins (D13)**

D9 takes the first n rows before gathering and uses TOPK only where its worst case can't exceed
SORT's best case (TOPK's cost depends on input order: measured 537 vs 489 on 31 payments).
D13 uses refs + key + not_null: each left row matches exactly one right row, so left positions are
IOTA, the matched key is the left key, and a few rows' lookups join only their keys.
Against the baseline: 7 programs improved, 19 unchanged, 0 regressed (t09 1.66x, t10 1.76x,
q0001 5.25x). 8 provided programs 1.93x, all 26 1.48x. 103 unit tests, ./evaluate 0 defects
over 4,557 runs, mutants 25/25.




 README.md                     |  72 +++++++++++-----------
 docs/PLAN.md                  |  47 ++++++++++----
 notes/AI_USAGE.md             |   3 +-
 notes/WORKLOG.md              |  18 ++++++
 src/minivm/facts.py           |   3 +-
 src/minivm/passes/__init__.py |   6 +-
 src/minivm/passes/fk_join.py  | 104 +++++++++++++++++++++++++++++++
 src/minivm/passes/topk.py     |  89 +++++++++++++++++++++++++++
 tests/test_optimizer.py       | 139 ++++++++++++++++++++++++++++++++++++++++++
 9 files changed, 430 insertions(+), 51 deletions(-)
### a15e111  2026-12-07 20:01

**Keep raw session files out of git (shipped in the zip); document them**




 .gitignore        |  4 ++++
 README.md         |  2 +-
 notes/AI_USAGE.md | 14 ++++++++++++--
 notes/WORKLOG.md  |  5 +++++
 4 files changed, 22 insertions(+), 3 deletions(-)
