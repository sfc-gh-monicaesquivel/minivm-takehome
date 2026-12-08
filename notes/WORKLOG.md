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

## 2026-12-07: Session 1 (evaluator built: PLAN tasks A2, A5, B1-B6, part of C)
Files: `evaluate` (sh wrapper), `src/minivm/{ir,schema,order,compare,datagen,evaluator}.py`,
`tests/programs/t01..t12.mini`, `tests/mutants/mutate.py`, `scripts/mutants.sh`, `tests/test_*.py`.

How it works
- The optimizer is run **once per program** (it only sees the schema, so its output can't depend on the
  data); crash / non-zero exit / empty output / >1 s (one retry for timing noise) = defect.
- Original vs optimized run through bin/minivm on `examples/data.json` plus 25 seeds x 7 profiles of
  generated data per program (small, empty, single, nulls, dupes, boundary, wide).
  Original errors -> skip; optimized errors -> defect; results differ -> defect.
- **Order rule.** The only way a program specifies order is SORT/TOPK. `order.py` instruments a copy of
  the original: after each SORT/TOPK it computes the dense rank of each sorted row (GROUP+GID over the
  gathered keys, so ties share a rank, using MiniVM's own equality: 1 == 1.00, NULL == NULL) and carries it
  through order-preserving steps (GATHER via sort positions, IDX, SLICE, the left side of joins, which the
  docs say emit pairs ordered by left then right, and GROUP's first-appearance numbering).
  If the rank reaches OUT, it is appended as an extra column. Comparison is then in rank order with ties
  compared as multisets; otherwise the whole result is compared as a multiset.
  A stable re-sort keeps the earlier rank as a tiebreak key. At a TOPK/SLICE cut, the last tie group can
  be any subset of the tied rows, but the values the tied rows share must match.
- Numbers: Decimal compare, |a-b| <= 1e-6 * max(|a|,|b|); INT-as-string and NUM scale handled.
  NULL only equals NULL; BOOL only equals BOOL; strings exact.
- Data generator: parents before children (refs, including self-refs), key uniqueness, not_null, check
  bounds, sorted order; values from small pools so joins match and ties occur, plus the program's literals
  and their neighbours (and dates built from YEAR/MONTH integer literals).

Results
- Identity optimizer: 0 defects over 20 programs, 3,520 runs, about 45-55 s (limit 120 s).
- Generator: 280/280 table sets accepted by minivm (minivm checks every constraint when it loads data).
- Mutants: 15/15 caught (drop_filter, drop_sort, gt_to_ge, drop_nvl, swap_join, nulls_first, is_to_eq,
  topk_off_by_one, drop_last_filter, drop_output_column, inject_error, garbage, empty, slow, crash).
- Unit tests: 20 pass, including correct rewrites that must NOT be flagged (tie permutations,
  filter moved before sort, sort added to an unordered program).

Issues found and fixed along the way
- `is_to_eq` and `topk_off_by_one` first survived. `IS x,'lit'` -> `EQ` is genuinely equivalent when the
  result only feeds IDX (NULL and FALSE are both dropped), so I added t02 that outputs the IS result.
  q0007's `YEAR=2023 AND MONTH=7` filter rarely matched more than 5 generated rows, so the generator
  now builds dates from integer literals.
- The TOPK tie-cut rule was too lax at first (any rows of the right count passed); tightened.
- The bin/minivm wrapper costs about 25 ms a call (uname, tr, xattr); the evaluator resolves the platform
  binary the same way the wrapper does and calls it directly (2.5x faster), falling back to the wrapper.
- `chmod` is blocked by org policy on this machine; executable bits are set via `git update-index --chmod=+x`.

Known limits / next
- The evaluator only uses the corpus schema (examples/schema.json); programs can bring their own
  `name.schema.json` / `name.data.json` next to them.
- Python data generation limits parallelism (about 1.5 cores); fine within budget.
- Next: optimizer passes (PLAN section D), starting with dead-code elimination.

## 2026-12-07: Session 1 (evaluator gap closing; NOT committed, awaiting review)
- User asked: do not commit until reviewed and tested; explain the mutants (plan B6).
- Drew the evaluator decision flow (24 scenarios) and listed which ones the mutants covered: 15/24 covered.
- Added 7 mutants: hang, div_zero_on_some_rows, dedupe, num_drift, upper_strings, stats_overfit,
  drop_nullable_check. Added 2 controls (correct rewrites that must pass): num_within_tol, rescale_num.
- Added corpus programs t13_div_error (skip path), t14_stats_trap, t15_check_nullable.
- mutants.sh now also requires controls to pass and the identity run to skip >= 1 pair.
- Bug found while testing the mutants: the operand regex in mutate.py ran across line breaks (`[^;]*`),
  so the type tracker saw nothing and 5 mutants were no-ops; fixed to `[^;\n]*`.
- Result: identity ok (4,029 runs, 19 skipped, 0 defects, 49 s); controls ok; 22/22 mutants caught;
  20 unit tests pass.
- docs/PLAN.md B1, B6, G4 updated with the scenario -> mutant table.
- Restructured the mutants at the user's request: one short script per mutant/control in
  `tests/mutants/NAME.py` (shared helpers in `_common.py`; `mutate.py` removed). Each reads a program
  from a file or stdin and prints the mutated version. `scripts/mutants.sh` loops over them and prints
  PASS/FAIL per script plus a total. Run: 25 passed, 0 failed (about 4 min). Not committed.

## 2026-12-07: Session 1 (evaluator: cheapest-first tiers + early stop; NOT committed, awaiting review)
- User asked how the evaluator checks cheapest-first and stops at the first failure. Honest answer: it only
  partly did. The optimizer phase waited for every program (hang took 9 s), there were no static checks, and
  dataset order put `small` before the cheaper `empty`/`single`.
- Implemented tiers: optimizer > static > data:real > empty > single > small > nulls > dupes > boundary > wide.
  Programs are ordered shortest first. On the first defect, queued checks are cancelled and running optimizer
  process groups are killed. Defect messages carry the tier; the summary prints the tiers that ran.
- The static tier (parse, single final OUT, OUT column count, use before set) is confirmed by one minivm run
  before it is reported, so a gap in our parser can't cause a false positive.
- Bugs found by the new tests: (1) a double kill raised PermissionError on macOS (killpg on a group that
  was already reaped), so both kills now go through `_kill`, which ignores that; (2) `as_completed`
  returns cancelled futures and `.result()` raised CancelledError, so they are skipped.
- Results: identity 4,029 runs, 19 skips, 0 defects, 48 s. Mutant suite 25/25. Unit tests 26 pass;
  flow tests ran 5 times in a row green.
  Timings: hang 9->3 s, slow 13->5 s, drop_nullable_check 1->6 s (tradeoff of strict tiers).

## 2026-12-07: Session 1 (optimizer D1-D4; NOT committed, awaiting review)
User asked for a dependency model per instruction, rule-by-rule implementation, and structural,
behavioral and performance correctness for every rule.

Approach
- Profiled every example first (`scripts/profile.py`: cycles per instruction from program prefixes).
  Findings: q0001/q0007 spend about 50% of cycles on string formatting (CAT/LEFT/UPPER) of all rows
  before a filter; every example has unused loads and gathers; q0002/q0003 have duplicates;
  q0002/q0003/q0006 have row-squared self-joins (not addressed yet).
- Dependency model (`deps.py`): SSA renaming first, because registers are overwritten (q0002 `t19_f`,
  q0007 `r39`), then def/users/liveness by name. Operand roles cover sort keys, both join outputs and
  `HJOIN j, j` (one register).
- Driver (`optimizer.py`): structure validated after every pass (shared `validate.py`, also used by
  the evaluator's static tier); a pass that raises or emits an invalid program is discarded; predictive
  time budget (a pass runs only if the slowest pass so far still fits in 0.5 s); the original is
  printed on any failure. `MINIVM_PASSES` selects passes; `MINIVM_DEBUG` logs discarded passes.
- `scripts/bench.py`: struct / rows / perf check per program plus the geometric mean.

Rule by rule (bench on examples/data.json; all rows ok and no program slower at every step;
./evaluate 0 defects over 4,029 runs after each rule)
| step | geo-mean | notable |
|---|---|---|
| D1 dce | 1.06x | q0004 1.36x |
| + D2 cse | 1.06x | q0003 1.01 -> 1.09x |
| + D3 gather_fold | 1.08x | q0004 1.51x, q0005 1.24x |
| + D4 sink | 1.19x | q0001 3.05x, q0007 2.70x, t07 1.46x |

Bugs caught before they could ship
- gather_fold: fresh names were not tracked within a pass, so two composed indexes were both `__c0`;
  the bench showed wrong rows on q0001/q0004/q0005 (out-of-range GATHER). Fixed with a shared `Names`.
- gather_fold: join sizes were estimated as max(|L|,|R|); self-joins are much larger, so folding made
  t08/q0006/q0007 slower. Now |L|*|R|/distinct(key), with key columns traced back to stats.
- cse: `HJOIN j, j, ...` (right positions only) could have merged with a two-output join; kept distinct.
- sink: `GATHER d, s, s` would have left its index undefined; skipped.

Performance of the optimizer itself
- 20,000-instruction stress programs: an all-live chain of sinkable UPPER/GATHER pairs first took
  0.78 s, too close to the limit. Added fast paths in the parser for lines without strings, cached
  operand roles, an in-pass deadline, and the predictive per-pass budget: now 0.54-0.56 s. The
  mostly-dead variant (q0001 repeated) takes 0.23 s. Both are unit tests.

Departures from docs/PLAN.md (written into the plan)
- D1: the plan said keep unused instructions that can error. Not needed: removing one can only remove
  an error, and when the original errors anything goes.
- D4: built "sink element-wise work past gathers" instead of general late materialization; the profile
  showed that's where the cycles were, and D3+D4 give the same effect on these programs.

Results: 55 unit tests pass; mutant suite 25/25; ./evaluate ./optimize 0 defects, 79 s on a machine
with load average ~6 from management agents (limit 120 s; the 100 s budget guards it).
Shell note: the persistent tool shell got stuck in an unclosed-quote state after a grep with backticks;
the rest of this session's commands ran in background shells.
- User reported many `ResourceWarning: unclosed file` lines from the tests. Cause: 18 places in tests/ and
  scripts/ read or wrote files with `open(p).read()` / `open(p, "w").write(...)` without closing them.
  src/minivm/ was already clean. I had been running the tests with `-W ignore`, which hid the warnings;
  I should not have suppressed them. All replaced with pathlib `read_text()` / `write_text()`, which close the
  file. Verified: `python3 -m unittest discover tests` (default warnings) shows 0 ResourceWarnings, 55 tests OK;
  scripts/profile.py and scripts/bench.py are clean with `-W error::ResourceWarning`; bench unchanged (1.19x).
- Results table (user request): `src/minivm/report.py` renders one row per program with test, runs (+skips),
  original and optimized cycles, original and optimized run time (median of 3 minivm runs, measured
  sequentially after the parallel checks so contention doesn't distort them), cycles factor and optimizer ms,
  plus a summary (geometric mean / min / max factor, total run time). Used by both ./evaluate (stderr) and
  scripts/bench.py. ./optimize's stdout stays the program only, as the assignment requires.
  Test values: PASS, FAIL (tier), stopped (a defect elsewhere ended the run), partial (budget ran out).
  Cycles are now recorded for a FAIL too (e.g. gt_to_ge on q0002: 3,617 -> 23,209, 0.16x).
  Observation: on the example data, run time is ~6-7 ms for both versions (process start-up dominates;
  tables are <= 86 rows), so cycles are the meaningful measure; the time columns show nothing got slower.
  Kept output lines that scripts and tests parse ("checked ... skipped N", "tiers run:", "DEFECT").

## 2026-12-07: Session 1 (optimizer D5 + D6; NOT committed, awaiting review)
- Profiled the optimized programs: q0001's top cost was a SORT of `lines` by (l_order, l_no), which the
  schema's `sorted` constraint says is already the stored order; q0007 sorts every order before filtering
  to July 2023.
- New `facts.py`: value origin (stored column the values come from; kept by GATHER/SLICE) and row space
  (same length on any data). Facts, not stats, so correctness can depend on them.
- D5 `constraints.py`: R1 sort matching `sorted` -> IOTA; R2 GATHER through IOTA of the same length -> the
  column; R3 check + not_null make a comparison always true -> IDX becomes IOTA, AND drops it;
  R4 NVL on not_null -> the column. Must-not tests: nullable column with the same check, bounds that
  don't imply the comparison, other sort keys/direction, no `sorted` constraint, non-direct key.
  Bench: 1.19x -> 1.26x; q0001 4.15x, t08 2.15x, t12 1.70x.
- D6 `filter_sort.py`: stable sort then filter == filter then stable sort. Found on review before testing:
  the rewrite needs every column to have the sort keys' length on any data, or the new GATHER could go out
  of range (a new error); added the row-space check and a test for it. Bench: q0007 3.92x, geo-mean 1.28x.
- Evaluator after D5: 0 defects (4,029 runs, 51 s). Full evaluator, unit tests and mutants after D6 below.
- After D6: ./evaluate ./optimize 0 defects (4,029 runs, 72 s under load), all unit tests pass (69),
  mutant suite 25/25. 20,000-instruction stress programs still under the 1 s limit (see below).
  Stress timings: all-live 20k chain 0.52 s, mostly-dead 20k program 0.26 s.
- Requirements check against minivm-onepager.pdf (20 items): 15 met, 4 partly (speed-up below the 1.5x
  target, evidence on unseen data limited to one schema, D5/D6 uncommitted, token numbers estimated),
  1 missing (raw AI session files: must be exported by the user). Fresh clone of the pushed repo ran
  ./optimize and ./evaluate as is: 0 defects, 64 s, no binaries tracked.
- Added tests/programs/u01_emp_dept.{mini,schema.json,data.json}: a program on a schema the optimizer had
  never seen (dept/emp with key, not_null, refs, check, sorted). Optimizer 1.52x; evaluator 0 defects over
  176 generated datasets for that schema. scripts/bench.py now uses per-program schema/data files like
  ./evaluate. Corpus: 24 programs; bench geo-mean 1.29x; ./evaluate 0 defects over 4,205 runs (55 s).

## 2026-12-07: Session 1 (#7 rewrite 1: self-join aggregate; NOT committed, awaiting review)
- passes/selfjoin_agg.py: HJOIN k,k + GATHER x,R + GROUP L + AGG + GFIRST  ->  GROUP k + AGG + GATHER via GID.
  Key facts from the docs: pairs are ordered by left position, so groups = rows with a non-NULL key (all rows
  with NULLEQ); HJOIN and GROUP share key equality; GROUP fails on incomparable keys exactly when HJOIN does.
  Cost from docs/cycles.md: ~24n + 12P vs ~15n with P >= n pairs, so cheaper on any data and no cost model needed.
- Tests: 5 aggregates x 2 key types x NULLEQ on/off, on data with NULL keys/values, 1 vs 1.00, 'a' vs 'a ',
  and an empty table; must-not cases; new corpus program t16_selfjoin_sum (different shape than q0006).
- Bench: q0006 1.04x -> 2.94x, t16 2.57x; geo-mean over 25 programs 1.29x -> 1.39x; all PASS, none slower.
- Checks: ./evaluate 0 defects over 4,381 runs (55 s); all unit tests pass; mutants 25/25;
  20k stress programs 0.50 s / 0.29 s.

## 2026-12-07: Session 1 (sort elimination when the order is unused; NOT committed, awaiting review)
- User pointed out that order only matters when the program specifies it. Agreed, with a refinement: a sort
  whose order doesn't reach OUT can still change VALUES if something downstream picks rows by position
  (TOPK/SLICE/GFIRST/GID).
- order.py now records which SORT/TOPK instructions determine the output order (OrderInfo.sources).
  q0004: free; q0005: both sorts count (the final sort is stable, so the first decides its ties).
- passes/sort_elim.py: SORT -> IOTA when the sort is not an order source and the values that depend on it only
  flow through order-insensitive steps, tracked with their row order so differently permuted values are never
  combined. Bugs found by tracing by hand before testing: (1) the first draft didn't track WHICH permutation
  a value is in (per-row vs per-group vs after a join), so it could pair the wrong rows; (2) OUT with only
  untouched values returned "keep the sort". Both fixed.
- A test expectation was wrong, not the rule: a GROUP after a sort numbers groups in sorted order, so the
  output order comes from the sort; moved to the must-keep cases.
- q0005's first sort is deliberately not dropped: it needs a uniqueness proof for the final sort's keys.
- Bench: q0004 1.51x -> 1.73x; 25 PASS; geo-mean 1.39x (unchanged at two decimals).
- Checks: ./evaluate 0 defects over 4,381 runs (57 s); all unit tests pass; mutants 25/25;
  20k stress programs 0.56 s / 0.30 s.

## 2026-12-07: Session 1 (D8 join algorithm choice; NOT committed, awaiting review)
- User asked why t04 has the same cycles: the optimizer leaves it unchanged (an inner join of two different
  tables, every instruction live). NULL regions aren't removed: NULLEQ keeps them, and example data has none;
  shown on a copy with NULL regions (identical results, the NULL-region pair kept).
- passes/join_choice.py: HJOIN gives the same result as NLJOIN, errors included (docs), so the choice is pure
  cost: NLJOIN ~ |L||R|(1+b), HJOIN ~ (|L|+|R|)(6+b). Both directions; switch only if >= 20% cheaper by the
  stats-based estimate. Runs last, after filters have moved.
- Tests: t04 -> HJOIN and cheaper; NULLEQ on/off with NULL keys and empty sides, both directions; STR-vs-INT
  keys fail in both; tiny categories table -> NLJOIN and cheaper; no corpus program slower.
- Bench: t04 1.13x, q0001 4.41x, t11 1.15x, u01 1.74x; 25 PASS; geo-mean 1.39x -> 1.42x.
- All suites: 84 unit tests OK; ./evaluate 0 defects over 4,381 runs (60 s, all tiers); stress 0.50 s / 0.29 s;
  mutants 25/25.

## 2026-12-07: Session 1 (commit e2ca663; git history note; AI usage)
- Committed and pushed the self-join rewrite, sort elimination and join choice (e2ca663).
- Added notes/GIT_HISTORY.md, generated from git log (summary table + per-commit files and line counts).
- notes/AI_USAGE.md restructured: model/tool table, a section for the measured /stats numbers (to be pasted
  by the user: /stats is a chat command the agent can't run), and the agent's per-block estimates (~1.44M).

## 2026-12-07: Session 1 (measured AI usage; commit cd70eef)
- /stats is not a command this Cortex Code client recognizes (it comes through as text). Found this
  session's usage in the on-disk session file, `responseMetadata.usage` in
  ~/.snowflake/cortex/conversations/.../efd14093-cead-4aec-84ec-b137176ce0aa.json.
  - 39 requests, 571,841 input tokens at the end (mostly read from cache: 571,243/571,841), 127 output
    tokens (last request only; the history log has no per-request totals).
  - ~27.5 estimated Snowflake credits for the day (snowwork_user_daily_estimated_credits), possibly
    including other Cortex Code sessions from the same day.
  - The record keeps only the last request's context size, not a cumulative total. So the token sum for
    the session is only estimated (~1.44M from the per-block guesses).
  - Also found the session transcript: .history.jsonl (2.1 MB, 641 lines).
- Relabeled the 1.5x geometric-mean speed-up in docs/PLAN.md as a self-chosen stretch target (the assignment only
  says "noticeably faster", with no number); the earlier requirements check called #7 "partly met" against
  that target. Also marked the D10 +-25% cost-estimate threshold as self-chosen.
- README rewritten as step-by-step usage with real captured outputs: setup, one program (optimize, compare,
  bench, evaluate), the 8 provided programs, all tests (new scripts/run_all_tests.sh: unit tests + bench +
  evaluator + mutants, QUICK=1 skips mutants), how to read the table, what a failure looks like.
- --programs in ./evaluate and scripts/bench.py now also accepts a single .mini file.

## 2026-12-07: Session 1 (plan text fixed; validations added; NOT committed, awaiting review)
- docs/PLAN.md: script names fixed (bench.sh -> bench.py, ci.sh -> run_all_tests.sh); validation lines that
  named test files never created (test_parser, test_roundtrip, test_opcodes, test_schema, test_driver,
  test_runner, test_compare, test_cost) now point at where those tests actually live.
- New tests/test_validation.py, one class per plan item:
  - G2 ExpectedResults: optimized q0001-q0008 give exactly examples/expected/*.json (rows and ncols),
    with cycles <= expected.
  - A4 OpcodeTable: opcodes.ALL equals the 57 opcodes in the docs index.
  - B1 Coverage: every opcode used by >= 1 corpus program; new scripts/coverage.py reports it.
    Added tests/programs/t17_gid_ne.mini, because GID and NE were never used (57/57 now).
  - D10 CostModel: cost.py's element-wise formulas (22 instructions), GATHER, and join_choice's NLJOIN/HJOIN
    formulas (INT and STR keys) equal bin/minivm's cycles exactly. Checked it isn't vacuous: CAT 123 = 123,
    DIV 46 = 46, EQ 32 = 32; a wrong result-byte count (116) would fail.
  - D10's self-chosen "whole-program estimate within +-25%" goal was replaced: no rule uses a whole-program
    estimate, only per-instruction comparisons, which are now tested exactly.
- Full suite after these changes: ALL CHECKS PASSED (92 unit tests; 26 programs PASS, geo-mean 1.40x
  because t17 adds a 1.00x program; ./evaluate 0 defects over 4,557 runs; mutants 25/25). README updated
  with that run's output and the 26-program counts; coverage.py added to its command table.

## 2026-12-07: Session 1 (D9 first-n/TOPK and D13 foreign-key lookups; NOT committed, awaiting review)
- Root cause of the 1.00x programs: 4 already minimal (t02, t06, t13, t17), 2 correct traps (t14 stats,
  t15 nullable check), 2 missing rules (t09 sort+slice, t10 join before group).
- Baseline of all 26 programs' cycles recorded first, to check per program: no regressions.
- passes/topk.py: R0/R1 take the first n rows before gathering; R2 SORT+SLICE -> TOPK.
  Tests caught two cost mistakes: (1) on an unknown 7-row table TOPK cost 143 vs 130, because the size
  estimate fell back to 1,000 rows; (2) even on 31 payments TOPK cost 537 vs 489. Measured SORT vs TOPK over
  8..8,000 rows: TOPK usually wins big but depends on input order, which stats can't see, so R2 now requires
  TOPK's worst case <= SORT's best case (large tables, tiny n, no string keys). Most of t09's gain is R1.
- passes/fk_join.py: refs + key + not_null => each left row matches exactly one right row: left positions
  are IOTA; matched key = left key; right positions of a few rows = join of just their keys.
- facts.py: a GATHER result now shares its index's row space (same length on any data), needed for R0.
- Per-program comparison against the baseline: 7 improved, 19 unchanged, 0 regressed, all 26 PASS.
  t09 1.66x, t10 1.76x, q0001 4.41x -> 5.25x; geo-mean 1.40x -> 1.48x.
- All suites after D9/D13: ALL CHECKS PASSED (103 unit tests; 26 programs PASS, geo-mean 1.48x; 8 provided
  programs 1.93x; ./evaluate 0 defects over 4,557 runs; mutants 25/25); 20k stress 0.50 s / 0.28 s.
  README example outputs refreshed from new runs (q0007 now 642 cycles, 4.04x).

## 2026-12-07: Session 1 (delivery)
- Committed D9/D13 (1d332e9). Copied the raw session files (.json and .history.jsonl, byte-identical) into
  ai-sessions/ and git-ignored them, as the user asked: they ship in the zip only.
- Built the delivery zip without bin/, caches or macOS metadata (see below).
