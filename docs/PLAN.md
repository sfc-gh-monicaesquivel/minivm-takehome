# Plan

Two parts:
1. **Take-home task list** (2–3 hours): every task with its **deliverable**,
   **definition of done (DoD)** and **validation tests**.
2. **A few days with unlimited compute and tokens:** how I'd take it further,
   with the same structure.

**Guiding principle: correctness before speed.** A rewrite that silently
changes results is worse than no rewrite. So the evaluator is built first,
and no optimization pass is enabled until it passes the evaluator.

## Global quality gates (apply to every task)

| Gate | Command | Required result |
|---|---|---|
| G1. Unit tests | `python3 -m unittest discover tests` | all pass |
| G2. Example check | `python3 scripts/bench.py` and `tests/test_validation.py` (`ExpectedResults`) | every example's rows match `examples/expected/` exactly, and optimized cycles ≤ original |
| G3. Evaluator on own optimizer | `./evaluate ./optimize` | exit 0, in ≤ 120 s |
| G4. Mutants caught | `sh scripts/mutants.sh` | every mutant caught; identity and controls not flagged; skip path exercised |
| G5. Time limit | `python3 scripts/bench.py` and `tests/test_optimizer.py` (`test_time_limit_on_20000_instructions`) | `./optimize` ≤ 1 s for every program, including a 20,000-instruction stress program |
| G6. Repo hygiene | `git ls-files \| xargs file \| grep -v text` | no binaries in the repo; work log and AI-usage notes updated in the same commit |

A task is done only when its own DoD **and** every gate that applies to it pass.

## Repository layout (target)

```
optimize, evaluate            sh wrappers -> python3 src/...
src/minivm/ir.py              parser, printer, IR
src/minivm/opcodes.py         opcode metadata
src/minivm/schema.py          schema loader
src/minivm/passes/*.py        optimization passes
src/minivm/optimizer.py       pass pipeline, time budget, fallback
src/minivm/evaluator.py       generator, runner, comparer
src/minivm/datagen.py         data generation that satisfies the constraints
tests/                        unittest suites
tests/programs/               extra hand-written programs
tests/mutants/NAME.py         one script per broken optimizer (mutant) or correct rewrite (control)
scripts/bench.py, scripts/mutants.sh, scripts/run_all_tests.sh, scripts/coverage.py, scripts/profile.py
docs/PLAN.md, notes/WORKLOG.md, notes/AI_USAGE.md, ai-sessions/
```

---

## Part 1: Take-home tasks

### A. Foundations

#### A1. Entry-point wrappers
- **Deliverable:** `optimize` and `evaluate` as `/bin/sh` scripts that
  `exec python3 "$(dirname "$0")/src/..." "$@"`.
- **DoD:** both run from any working directory, with standard-library Python
  only, and pass through stdout, stderr and the exit code.
- **Validation:**
  - Running `./optimize examples/programs/q0001.mini examples/schema.json` from
    the repo root and from `/tmp` gives the same output.
  - Wrong argument count → usage on stderr, exit 2.
  - `grep -r "^import\|^from" src` shows only standard-library modules.

#### A2. Parser
- **Deliverable:** `ir.parse(text) -> Program`: a list of
  `Instr(op, outs, ins, comment, line)`, covering comments, registers,
  literals (INT, NUM, STR with escapes, DATE, NULL, BOOL),
  `table.column` refs and sort keys (`ASC/DESC`, `NF/NL`).
- **DoD:** parses all 8 examples, plus every syntax form in
  `docs/language.md`; bad input raises `ParseError` with the line number.
- **Validation:** `tests/test_evaluator.py` (`Parser`):
  - one test per literal type and sort-key form;
  - all examples parse;
  - the malformed inputs in `docs/language.md` are rejected.

#### A3. Printer and round trip
- **Deliverable:** `ir.render(Program) -> str`.
- **DoD:** `parse(render(parse(p)))` equals `parse(p)`, and the printed
  program runs identically in minivm.
- **Validation:** `tests/test_evaluator.py` (`test_roundtrip_examples`) and `tests/test_optimizer.py`
  (`test_examples_round_trip_through_ssa`): for every example, the printed
  program gives the **same rows and the same cycles** as the original in
  `bin/minivm`.

#### A4. Opcode metadata
- **Deliverable:** `opcodes.py`. For every opcode: which operands are outputs
  and which inputs, the operand kinds, whether it's element-wise, whether it
  can error, and whether it preserves row order.
- **DoD:** every opcode listed in `docs/instructions/README.md` has an entry.
- **Validation:** `tests/test_validation.py` (`OpcodeTable`):
  - the opcode set in the table equals the set parsed from the docs index;
  - for each opcode, a small program runs in minivm and the read/write
    metadata is consistent with it.

#### A5. Schema loader
- **Deliverable:** `schema.load(path)` returning tables, column types,
  `key`, `not_null`, `refs`, `check`, `sorted` and `stats`. Names are
  normalized to be case-insensitive.
- **DoD:** loads `examples/schema.json`, plus the output of
  `bin/minivm --schema` on any table set.
- **Validation:** covered through the tests that load `examples/schema.json` and
  `u01_emp_dept.schema.json` (`tests/test_datagen.py`, `tests/test_optimizer.py`); no separate file:
  - loaded values match hand-checked values from `examples/schema.json`;
  - mixed-case names resolve;
  - missing optional sections load as empty.

#### A6. Optimizer driver with fallback
- **Deliverable:** `optimizer.py`, which runs the pass pipeline under a 0.8 s
  budget. If any exception occurs or the budget runs out, it prints the
  original program unchanged.
- **DoD:** never crashes and never goes over 1 s; with no passes enabled, the
  output runs identically to the input.
- **Validation:** `tests/test_optimizer.py` (`Driver`):
  - a pass that raises an exception → output equals the input;
  - a pass that sleeps → output equals the input, total time < 1 s;
  - a 20,000-instruction generated program finishes in < 1 s.

### B. Evaluator (`./evaluate OPTIMIZER`), built before the optimizer

#### B1. Test corpus
- **Deliverable:** corpus loader that combines `examples/programs/*.mini` and
  `tests/programs/*.mini`. Hand-written programs target each opcode family:
  joins, grouping, sort and top-k, strings, dates, NULL logic.
- **DoD:** at least 20 programs, and every opcode appears in at least one.
  Also includes targeted programs: `t13_div_error` (the original errors on some
  data), `t14_stats_trap` (a filter true on the example data only),
  `t15_check_nullable` (a check-constrained but nullable column), and
  `u01_emp_dept` (a schema other than the example's, with its own
  `.schema.json` and `.data.json` next to it).
- **Validation:** `python3 scripts/coverage.py` reports opcode coverage (57/57 used, after
  adding `t17_gid_ne` for `GID` and `NE`), checked by `tests/test_validation.py` (`Coverage`); every corpus program
  runs without error on `examples/data.json`.

#### B2. Data generator that satisfies the constraints
- **Deliverable:** `datagen.generate(schema, seed, profile) -> table-set JSON`.
- **DoD:**
  - Generates parent tables before the tables that reference them, and honors
    `key`, `not_null`, `refs`, `check` and `sorted`.
  - Profiles: `empty`, `single`, `nulls`, `dupes`, `boundary` (check bounds,
    literals from the program ±1), `strings` (empty, trailing spaces, mixed
    case), `numscale` (`1.0` vs `1.00`), `dates` (month and year ends, leap
    days), `stats-like` (follows the histograms and common values), and
    `mutate-real` (perturbs `examples/data.json`).
  - The same seed always gives the same output.
- **Validation:** `tests/test_datagen.py`:
  - for 500 seeds × every profile, `bin/minivm` accepts the generated
    table set; it checks every constraint itself, so any violation is an error;
  - same seed → byte-identical JSON;
  - each profile yields its target property (e.g. `empty` has 0 rows, `nulls`
    has ≥ 1 NULL per nullable column).

#### B3. Differential runner
- **Deliverable:** `evaluator.check(optimizer, program, tables) -> Verdict`.
- **DoD:**
  - Original errors → `SKIP`.
  - Optimizer crashes, exits non-zero, takes > 1 s, or prints an empty or
    invalid program → `DEFECT`.
  - Optimized program errors when the original didn't → `DEFECT`.
  - Result mismatch (B4) → `DEFECT`; otherwise `OK`.
- **Validation:** `tests/test_evaluator.py` and `tests/test_evaluator_flow.py`, plus the
  mutant suite: one test per verdict path, using
  tiny stub optimizers.

#### B4. Result comparer
- **Deliverable:** `compare(orig, opt, ordered: bool) -> diff | None`.
- **DoD:**
  - `ncols` must be equal.
  - **Ordered** only if the original's `OUT` columns come from a
    `SORT` or `TOPK` chain. Otherwise rows are compared as a multiset.
  - When ordered, rows that tie on the sort keys may appear in any order.
  - Numbers: `|a-b| ≤ 1e-6 · max(|a|,|b|)`, and NUM strings are parsed with
    `decimal`. INT given as a string compares equal to the JSON integer.
    NULL matches only NULL.
- **Validation:** `tests/test_evaluator.py` (`ValueRules`, `OrderRules`):
  - permuted rows: equal when unordered, unequal when ordered;
  - ties permuted under a sort: equal;
  - `"250.00"` equals `250.0000001` (within tolerance), and `"250.00"` vs
    `250.01` is unequal;
  - `null` vs `0`: unequal;
  - a different number of duplicate rows: unequal.

#### B5. CLI, budget, tiers and reporting
- **Deliverable:** `./evaluate OPTIMIZER`, which runs checks in **tiers, cheapest first**,
  and **stops at the first tier that finds a defect** (unless `--keep-going`):

  | Tier | What | Cost |
  |---|---|---|
  | optimizer | run the optimizer once per program, shortest programs first; crash, no output, >1 s (one retry), hang (killed at 3 s) | 1 process per program |
  | static | optimized text parses, ends with its only `OUT`, same `OUT` column count as the original, no register read before it is set; confirmed with one minivm run so a parser gap can't cause a false alarm | no data runs |
  | data:real | original vs optimized on `examples/data.json` | 1 dataset |
  | data:empty → single → small → nulls → dupes → boundary → wide | generated datasets that satisfy the schema, one kind per tier, smallest first | 25 seeds each |

  - Within a tier, checks run in parallel, shortest programs first; a tier finishes
    before the next one starts.
  - On the first defect, queued checks are cancelled and still-running optimizer
    processes are killed (with their whole process group).
  - Stops scheduling new tiers after the budget (default 100 s; the limit is 120 s).
  - Exits 1 on a defect, 0 if none, 2 on usage errors.
- **DoD:** each defect report names the tier, the program, the dataset kind and seed,
  and gives a single `bin/minivm` command that reproduces it. The summary lists
  the tiers that ran.
- **Validation:**
  - `time ./evaluate ./optimize` takes ≤ 120 s (now about 48 s, all tiers run);
  - `tests/test_evaluator_flow.py`:
    - `static_problems` unit tests;
    - the tiers are in cheapest-first order;
    - a static defect stops before any data tier (`tiers run: optimizer > static`);
    - a hanging optimizer is reported in < 6 s;
    - `--keep-going` runs every tier;
  - a reported defect reproduces by rerunning the command in the report;
  - the identity optimizer exits 0.
- **Results table** (`src/minivm/report.py`, shared with `scripts/bench.py`): one row per
  program with test (PASS / FAIL (tier) / stopped / partial), runs (+ skips), original and
  optimized cycles, original and optimized minivm run time (median of 3, measured one at a time
  after the checks), cycles factor and optimizer time, plus a summary line (geometric mean,
  min, max). On the example data, run time is dominated by process start-up (~6 ms), so cycles
  are the meaningful measure.
- **Status:** done. `hang` 9 s → 3 s, `slow` 13 s → 5 s; `garbage`, `inject_error` and
  `drop_output_column` are caught at the static tier with no data runs.
  Tradeoff: `drop_nullable_check` takes 1 s → 6 s, because its NULL data now runs
  after the cheaper empty and single tiers.

#### B6. Mutant self-test
- **Deliverable:** one short script per mutant or control in `tests/mutants/NAME.py`
  (shared helpers in `tests/mutants/_common.py`), plus the runner `scripts/mutants.sh`.
  Each script reads a program from a file or stdin and prints the mutated version:
  `python3 tests/mutants/NAME.py [program.mini|-] [schema.json]`. Called with a
  program and a schema, it has the same interface as `./optimize`.
  Controls are marked by a docstring that starts with `CONTROL`.
  A **mutant** is a deliberately broken optimizer with the same interface as
  `./optimize`; a **control** is a deliberately *correct* but unusual rewrite.
  Together they test the evaluator: mutants must be caught (no blind spots)
  and controls must pass (no false alarms).
- **Scenarios and the mutant or control that covers each** (numbers match the
  evaluator flow diagram):

| # | Scenario | Covered by | Expected |
|---|---|---|---|
| 1 | Optimizer crashes | `crash` | caught |
| 2 | Optimizer slower than 1 s | `slow` (sleeps 2 s) | caught |
| 3 | Optimizer hangs | `hang` (sleeps 60 s; killed at 3 s) | caught |
| 4 | Optimizer prints nothing | `empty` | caught |
| 5 | Output is not a program | `garbage` | caught |
| 6 | Optimized program always errors | `inject_error` | caught |
| 7 | Optimized program errors only on some data | `div_zero_on_some_rows` (adds `DIV 1, o_qty`) | caught on generated data |
| 8 | Original errors on some data → skip | corpus `t13_div_error.mini` + `mutants.sh` requires skipped > 0 | skip path runs |
| 9 | Wrong number of columns | `drop_output_column` | caught |
| 10 | Order dropped | `drop_sort` | caught |
| 11 | Wrong NULL placement | `nulls_first` | caught |
| 12 | Same rows, wrong sequence | `swap_join` | caught |
| 13 | Tied rows reordered | unit tests `test_ties_may_permute`, `test_stable_resort_*` | not flagged |
| 14 | Wrong rows at a TOPK/SLICE cut | `topk_off_by_one` + unit test `test_topk_ties_at_cut` | caught |
| 15 | Filter dropped | `drop_filter`, `drop_last_filter` | caught |
| 16 | Comparison boundary changed | `gt_to_ge` | caught |
| 17 | Duplicate count changed | `dedupe` (DISTINCT over the output) | caught |
| 18 | NULL semantics changed | `drop_nvl`, `is_to_eq` | caught |
| 19 | Numeric error beyond 1e-6 | `num_drift` (× 1.00001) | caught |
| 20 | Numeric error within 1e-6 / different NUM scale | controls `num_within_tol` (× 1.0000001), `rescale_num` (+ 0.000) | not flagged |
| 21 | String case changed | `upper_strings` | caught |
| 22 | Rewrite that's only right on the example data (uses stats) | `stats_overfit` + corpus `t14_stats_trap.mini` | caught on generated data |
| 23 | Filter removed using `check` though the column is nullable | `drop_nullable_check` + corpus `t15_check_nullable.mini` | caught on NULL data |
| 24 | Correct optimizer not flagged | identity (`cat`) | not flagged |

- **DoD:** `./evaluate` exits non-zero for **every** mutant, exits 0 for the
  identity optimizer and for every control, and the identity run skips at
  least one (program, dataset) pair because the original errored.
- **Validation:** `sh scripts/mutants.sh [NAME ...]` loops over the scripts and prints a PASS/FAIL line per mutant
  and control and exits non-zero on any survivor, false positive, or unused
  skip path. This is gate G4.
- **Status:** done. 22/22 mutants caught, 2/2 controls and identity pass,
  19 skips: 25/25 checks pass (about 4 minutes for the whole suite).

### C. Benchmark tooling

#### C1. Benchmark script
- **Deliverable:** `scripts/bench.py [OPTIMIZER]`. Prints the same results
  table as `./evaluate` (test, cycles, run times, factor, optimizer time) for
  each program. The test is PASS only if three checks hold: **struct** (passes `validate.py`), **rows** (same results on
  `examples/data.json` under the evaluator's rules) and **perf** (cycles no
  higher than the original's, optimizer ≤ 1 s). It ends with the
  geometric-mean speed-up. `scripts/profile.py program.mini` shows which
  instructions cost the most, which is how the rules below were chosen.
- **DoD:** exits non-zero on any failed check.
- **Validation:** with the identity optimizer it shows 1.00× everywhere, and the
  cycles equal `examples/expected/*.json`.
- **Status:** done.

#### C2. Results log
- **Deliverable:** the bench result in `notes/WORKLOG.md` after each pass is added.
- **DoD:** a before/after entry for every pass.
- **Status:** done for D1–D4.

### D. Optimization passes (safest first)

**Architecture** (`src/minivm/`):
- `deps.py`: the **dependency model**. The program is put in SSA form (every
  overwritten register gets its own name), then `Graph` gives each register's
  defining instruction, its users, and the set of instructions that reach `OUT`.
- `optimizer.py`: the pipeline. It validates the structure after **every**
  pass (`validate.py`) and discards any pass that raises or produces an invalid
  program. It runs a pass only if the slowest pass so far still fits in the
  0.5 s budget, and prints the original if anything fails.
- `sizes.py`, `types.py`, `cost.py`: estimated row counts (from stats; joins
  as `|L|·|R| / distinct(key)`), column types, and per-instruction cycles
  (docs/cycles.md). They are used **only** to decide whether a rewrite pays
  off, never whether it is correct.

**Every pass must:**
- (a) have unit tests for the intended rewrite **and** for cases where it must not fire;
- (b) keep **structure** (validate.py), **behavior** (`./evaluate` 0 defects) and
  **performance** (bench: no program slower, optimizer < 1 s, including
  20,000-instruction stress programs);
- (c) be switchable on and off with `MINIVM_PASSES=...`.

**One safety rule used throughout:** removing an instruction can never create
an error, because if it would have failed, the original fails and anything
goes. *Moving* work onto rows the original never computed could create one, so
every pass below only evaluates operations on rows the original also evaluated.

#### D1. Dead-code elimination (done)
- **Deliverable:** `passes/dce.py`: keep only instructions in `Graph.live()`.
- **Change from the earlier plan:** that plan said to keep any unused
  instruction that can error. That isn't needed: removing it can only remove an
  error, and when the original errors anything goes. So every unused
  instruction is removed.
- **Validation:** unit tests (unused removed, live kept, overwritten register,
  unused `DIV 1, 0` removed); `./evaluate` 0 defects.
- **Result:** geometric mean 1.06×; q0004 1.36×.

#### D2. Common-subexpression elimination (done)
- **Deliverable:** `passes/cse.py`: the same `(op, operands)` in SSA form is
  computed once. Symmetric ops (`ADD`, `MUL`, `EQ`, `NE`, `IS`, `AND`, `OR`)
  compare operands as sets; table and column names case-insensitively.
- **Must not merge:** different literals or literal scales (`1.0` vs `1.00`), a
  different sort direction or NULL placement, `NULLEQ` vs not, or a
  `HJOIN j, j, ...` (right positions only) with a two-output join.
- **Validation:** unit tests for each of those cases and for overwritten
  registers; `./evaluate` 0 defects.
- **Result:** q0003 1.01× → 1.09×.

#### D3. GATHER folding (done)
- **Deliverable:** `passes/gather_fold.py`. `GATHER(GATHER(x,i),j)` becomes
  `GATHER(x, GATHER(i,j))`; the composed index is shared by every column with
  the same `(i, j)`. Applied only when the estimated saving is positive.
- **Correctness:** `GATHER i, j` checks `j` against `len(i)`, the same check the
  original's second gather makes.
- **Validation:** unit tests (2- and 3-level chains, a single column not worth
  folding, out-of-range data); `./evaluate` 0 defects.
- **Result:** geometric mean 1.08×; q0004 1.51×, q0005 1.24×.
- **Bugs found by the bench before the evaluator ran:** two composed indexes
  got the same fresh name, giving wrong results on 3 examples; and join sizes
  were badly underestimated, so folding made 3 programs slower. Both fixed.

#### D4. Sink element-wise work past gathers (done; replaces "late materialization")
- **Deliverable:** `passes/sink.py`. `GATHER(F(a, b), i)` becomes
  `F(GATHER(a, i), GATHER(b, i))` when every user of `F`'s result is such a
  gather, and the cost model says it's cheaper. Followed by CSE and DCE.
- **Correctness:** `F` is element-wise, so it commutes with selecting rows.
  `F` then runs only on rows the original computed it on, so it can't add an
  error. A gather by its own result (`GATHER d, s, s`) is left alone.
- **Validation:** unit tests (string work moves after the filter; not sunk
  when the full value is also used; a `DIV` that errors only on filtered rows;
  through a join and `TOPK`); `./evaluate` 0 defects.
- **Result:** geometric mean 1.19×; **q0001 3.05×, q0007 2.70×**, t07 1.46×.
- Why it replaced late materialization: the profile showed q0001 and q0007
  spend half their cycles on string formatting of every row before a filter.
  D3 + D4 together give the "materialize late" effect for these programs.

#### D5. Constraint-based simplification (done)
- **Deliverable:** `passes/constraints.py`, using `facts.py`: each register's
  **value origin** (the stored column its values come from; kept by `GATHER`
  and `SLICE`) and **row space** (registers guaranteed to have the same length
  on any data). These are facts from the constraints, not stats, so
  correctness decisions can use them.
- **Rules:**
  - R1 a `SORT` whose keys are direct loads of a prefix of the table's
    `sorted` columns, all `ASC`, with `NF` or a `not_null` column, becomes
    `IOTA`: the identity permutation;
  - R2 `GATHER x, IOTA(s)` with `x` the same length as `s` is `x`;
  - R3 a comparison that the column's `check` bounds make true for every
    allowed value **and** the column is `not_null`: `IDX` of it becomes `IOTA`,
    `AND` with it disappears;
  - R4 `NVL` on a `not_null` column is the column.
- **Must not fire:** a nullable column with the same check (its NULL rows are
  filtered); bounds that don't imply the comparison (`GE 2`, `GT 1`, `LT 500`,
  `EQ 1`, `LE 499` on `[1, 500]`); a sort with other keys, order or
  direction; a table with no `sorted` constraint; a key that isn't a direct load.
- **Validation:** unit tests for each rule and each must-not case; `./evaluate`
  0 defects.
- **Result:** geometric mean 1.19× → 1.26×; q0001 3.05× → **4.15×** (its
  `SORT` of `lines` was the most expensive instruction); t08 2.15×, t12 1.70×.

#### D6. Filter before sort (done; the sort part of "filter pushdown")
- **Deliverable:** `passes/filter_sort.py`. `SORT → gather → element-wise
  predicate → IDX` becomes `predicate → IDX → SORT` of the kept rows only.
- **Correctness:** a stable sort then a filter equals the filter then a stable
  sort (ties keep their stored order either way). The predicate still runs on
  every row, so it can't add an error. Applied only when every column involved
  has the sort keys' length on any data (row-space fact; otherwise the new
  gather could go out of range), and only when the old sort and the sorted
  columns end up unused, so a sort is never added.
- **Validation:** unit tests (moves before the sort; ties with NULL keys keep
  their order; a sort used elsewhere and columns of other lengths are left
  alone); `./evaluate` 0 defects.
- **Result:** q0007 2.70× → **3.92×**; geometric mean 1.28×.
- **Not done yet:** pushing filters below **joins** (q0001's `orders` filter is
  already applied before its join; the other two joins in q0001 run on every
  line). That's join reordering, kept for later.

#### D11. Self-join aggregate → group aggregate (done; requirement #7, rewrite 1)
- **Deliverable:** `passes/selfjoin_agg.py`. The SQL idiom "each row with an
  aggregate over its group", written as `HJOIN k, k` → `GATHER x, R` →
  `GROUP L` → `GMAX`/`GMIN`/`GSUM`/`GCOUNTV`/`GCOUNT` → `GFIRST`, becomes
  `GROUP k` on the rows whose key can match, the aggregate per key, and
  `GATHER … GID` back to one value per row.
- **Correctness:**
  - Pairs are ordered by left position, so the left rows that have partners
    are exactly the non-NULL-key rows (all rows with `NULLEQ`), in order;
    every such row partners at least with itself.
  - `HJOIN` and `GROUP` use the same key equality (`1` = `1.00`, strings by
    bytes; `NULLEQ` like `GROUP`'s NULL = NULL). So each row's partner values
    are exactly its group's values, and the aggregates depend only on that
    multiset.
  - `GROUP` fails on incomparable keys exactly when `HJOIN` did.
- **Cost:** with n rows and P ≥ n pairs, roughly 24n + 12P cycles become
  about 15n, cheaper on any data, so no cost model is needed.
- **Must not fire:** different keys on each side; the pair positions or the
  partner column used elsewhere; grouped by anything other than the left
  positions; a partner column of a different length than the key.
- **Validation:**
  - 5 aggregates × numeric and string keys × with and without `NULLEQ`, on
    data with NULL keys and values, `1`/`1.00` keys, trailing-space keys,
    and an empty table;
  - must-not tests;
  - a new corpus program `t16_selfjoin_sum` of a different shape (per-order
    sum and max over `lines`);
  - `./evaluate` 0 defects.
- **Result:** q0006 1.04× → **2.94×**, t16 **2.57×**; geometric mean 1.29× → **1.39×**.

#### D12. Sort elimination when the order is unused (done)
- **Deliverable:** `passes/sort_elim.py`. It replaces a `SORT` with `IOTA` (the
  identity order) when (a) the order analysis (`order.py`, the same one the
  evaluator uses) says this sort doesn't determine the output order, and (b)
  nothing after it depends on the order for its values.
- **How (b) is checked:** every register that depends on the sort is tracked
  as "same values, rows in order o" or "positions into those rows". Allowed
  steps: element-wise ops, gathers, `IDX` filters, joins with one permuted
  key, and order-free aggregates (`GSUM`, which is exact and
  order-independent, `GCOUNT`, `GCOUNTV`, `GMIN`, `GMAX`). Values combined row
  by row must be in the same order. Anything that picks rows by position
  keeps the sort: `TOPK`, `SLICE`, `GFIRST`, `GID`, a later `SORT`, positions
  used as data.
- **Order analysis extended:** `order.py` now records which `SORT`/`TOPK`
  instructions determine the output order, including through a later stable
  sort's ties and through `GROUP`'s first-appearance numbering.
- **Validation:**
  - a sort before a filter and one-row totals (q0004's shape), on NULL-heavy
    and empty data;
  - a sort before a join and totals;
  - 8 must-keep cases: the order reaches `OUT`; `SLICE`; `GFIRST`; `GID`;
    positions output; mixed with unsorted rows; a later stable sort's ties;
    groups numbered in sorted order;
  - `./evaluate` 0 defects.
- **Result:** q0004 1.51× → **1.73×**.
- **Not covered, deliberately:** q0005's first sort. The order analysis says it
  determines the output order, through the final sort's ties. Dropping it
  would need a proof that the final sort's keys are unique, from the `key` of
  the grouped and joined columns. That's left for later, so the rule stays
  strictly inside the order analysis.

#### D7. Sort postponement
- **Deliverable:** `passes/sort_late.py`. Moves a `SORT` that sets the output
  order to the end, so it sorts only the final rows.
- **DoD:**
  - applied only if the instructions in between keep row order, or if the
    sort keys can be carried to the end;
  - the order of ties matches the original (stable sort: carry the original
    row position as a final tiebreak key).
- **Validation:**
  - unit test where tie order would differ without the tiebreak key;
  - the evaluator's ordered comparison passes on the `dupes` profile.

#### D8. Join algorithm choice (done; build side and join removal not done)
- **Deliverable:** `passes/join_choice.py`. Picks `NLJOIN` or `HJOIN`,
  whichever is estimated cheaper, in both directions.
- **Correctness:** docs/instructions/joins.md says `HJOIN` "gives the same
  result as `NLJOIN`, errors included; only the cost differs". So the switch
  is a pure cost decision and can't change any result or error.
- **Cost (docs/cycles.md):** `NLJOIN` ≈ |L|·|R|·(1 + key bytes); `HJOIN` ≈
  (|L| + |R|)·(6 + key bytes); output pairs cost the same either way. Sizes
  come from the stats. It switches only when the estimated saving is ≥ 20% of
  the join's cost. `NLJOIN` wins for very small tables (e.g. 8 products × 4
  categories).
- **Validation:**
  - t04 becomes `HJOIN` and is cheaper;
  - same results with and without `NULLEQ`, on data with NULL keys, an empty
    left side and an empty right side, compared in both directions;
  - incomparable keys (STR vs INT) fail with both algorithms;
  - a tiny table switches `HJOIN` → `NLJOIN` and is cheaper;
  - no corpus program gets slower;
  - `./evaluate` 0 defects.
- **Result:** t04 1.00× → **1.13×**, q0001 4.15× → **4.41×**, t11 1.00× → 1.15×,
  u01 1.52× → 1.74×; geometric mean 1.39× → **1.42×**.
- **Not done:** choosing the build/probe side, and removing joins guaranteed
  by `refs` (join reordering is listed as rewrite 3 in requirement #7).

#### D9. First n rows early, and TOPK (done)
- **Deliverable:** `passes/topk.py`.
  - R0 `GATHER x, SLICE(IOTA s, n)` → `SLICE x, n`.
  - R1 `SLICE(GATHER x, i), n` → `GATHER x, SLICE(i, n)`: gather only the
    first n rows. Never more expensive, and it checks a subset of the indexes,
    so it can only lose errors.
  - R2 `SLICE(SORT keys), n` → `TOPK n, keys`: docs define `TOPK` as the first
    n positions of the same stable order, so ties are identical.
- **Cost finding:** `TOPK` is usually far cheaper (8,000 rows, n = 4: 220k →
  48k cycles), but its cost depends on the input order. On `payments` (31
  rows, n = 4) it cost **537 vs `SORT`'s 489**. The stats can't predict the
  input order, so R2 applies only when `TOPK`'s *worst case* is at most
  `SORT`'s *best case*, and never with string keys. That's very large tables
  and tiny n. R1 is where most of the gain comes from.
- **Validation:** `TopK` tests (slice before gathers; tiny or unknown tables
  keep the sort; R2 only where never slower, checked on ascending and random
  8,000-row inputs; ties at the cut identical for n = 1, 4, 10, 40; must-not
  cases); `./evaluate` 0 defects.
- **Result:** t09 1.00× → **1.66×**; also q0007 and t08.

#### D13. Foreign-key lookup joins (done)
- **Deliverable:** `passes/fk_join.py`. A join is a *lookup* when the right
  key is a direct load of a table's whole single-column `key`, and the left
  key's column `refs` it and is `not_null`. Then every left row matches
  exactly one right row, on any data with the schema. Three rewrites:
  - F1 the left positions are `IOTA` (and gathers through them disappear);
  - F2 the matched right key is the left key (same column type only);
  - F3 the right positions of a few rows = a join of just those rows' keys,
    so t10 joins ~8 group keys instead of 86 lines.
- **Must not fire:** a nullable foreign key (`p_supp`); no `refs`
  (`o_cust`); a right side that isn't the whole key (`l_order`). Each is
  checked on NULL-heavy generated data.
- **Validation:** `ForeignKeyJoin` tests (t10; left positions and matched
  key; a filtered left key on 60 generated datasets; must-not cases);
  `./evaluate` 0 defects.
- **Result:** t10 1.00× → **1.76×**; also q0001 4.41× → **5.25×**, q0004, q0005.

#### D10. Cost model
- **Deliverable:** `cost.py`. Estimates cycles using `docs/cycles.md` and the
  schema stats: row counts, selectivity from histograms and `common`, and
  `avg_bytes`. Passes call it to decide whether to keep a rewrite.
- **DoD:** the per-instruction cost formulas the rules decide with match
  `bin/minivm`'s cycles exactly, given the true row counts and string bytes;
  no accepted rewrite raises the real cycles on any example. (The earlier
  self-chosen goal, "the whole-program estimate within ±25%", was dropped: no
  rule uses a whole-program estimate, only per-instruction comparisons.)
- **Validation:**
  - `tests/test_validation.py` (`CostModel`): 22 element-wise instructions,
    `GATHER`, and `NLJOIN`/`HJOIN` on INT and STR keys, each compared with
    minivm's cycles;
  - the bench table shows no regressions.
- **Status:** done. The row-count *estimates* (`sizes.py`, from stats) remain
  approximate; they only choose between rewrites that are already correct.

### E. Deliverables (submission)

#### E1. Git history
- **DoD:** one commit per task, with a descriptive message; never force-pushed.
- **Validation:** `git log --oneline` lists the tasks in order.

#### E2. AI usage notes
- **DoD:** `notes/AI_USAGE.md` lists each model, what it was used for, and
  tokens or spend per session.
- **Validation:** the total is filled in before submitting.

#### E3. Raw AI sessions
- **DoD:** unedited session exports in `ai-sessions/`, one per session.
- **Validation:** the file count matches the number of sessions in the work log.

#### E4. Fresh-clone check
- **DoD:** on a fresh clone with `bin/minivm` copied in, all of G1–G6 pass
  with no other setup.
- **Validation:** `git clone … /tmp/fresh && cp -r bin /tmp/fresh/ && cd /tmp/fresh && sh scripts/run_all_tests.sh`.
  `run_all_tests.sh` runs the unit tests, the benchmark, the evaluator and the mutant suite.

### Overall definition of done (take-home)
1. G1–G6 all pass on a fresh clone.
2. Every example's rows match, with a **noticeably** lower cycle count. "Noticeably faster"
   is the assignment's only wording; it gives no number.
   - **Self-chosen stretch target (not a requirement):** ≥ 1.5× geometric-mean
     speed-up. It was picked when writing this plan as a concrete reading of
     "noticeably" (about a third fewer cycles on average), with no other basis.
   - **Current:** 1.42× geometric mean over 25 programs (up to 4.41×, none slower).
     That meets the assignment's wording in my judgment, but is below the
     stretch target.
3. Every mutant is caught; `./evaluate ./optimize` exits 0.
4. `docs/PLAN.md`, `notes/WORKLOG.md`, `notes/AI_USAGE.md` and `ai-sessions/` are complete.

---

## Part 2: A few days with unlimited compute and tokens

### Day 1: Make correctness something I can rely on

| Task | Deliverable | DoD | Validation |
|---|---|---|---|
| 2.1 Reference interpreter | `src/minivm/interp.py` with the exact semantics and cycle count | Matches `bin/minivm` exactly (rows, errors, cycles) | 1M random (program, data) pairs with 0 differences; a test for every opcode |
| 2.2 Random program generator | `progen.py` producing well-typed programs from SQL-like templates | Covers every opcode and constraint combination | Coverage report shows 100% of opcodes; ≥ 99% of generated programs run without error |
| 2.3 Large-scale fuzzing with test-case shrinking | Distributed fuzzer + delta-debugging shrinker | Shrinks failures to ≤ 10 instructions and ≤ 5 rows | Planted bug found and shrunk in < 10 min; nightly run with 0 open defects |
| 2.4 SMT checks of rules | Z3 encoding of NULL-aware predicate and constraint rules | Every local rule from D5 and D9 is proven | Proof script exits 0; a deliberately wrong rule is rejected |

### Day 2: Optimize with a proper query-planner design

| Task | Deliverable | DoD | Validation |
|---|---|---|---|
| 2.5 Lift to relational plan | `lift.py` (MiniVM → plan) and `lower.py` (plan → MiniVM) | Lift + lower works on 100% of the corpus | Results identical to the original on all fuzz cases |
| 2.6 E-graph optimizer | Equality saturation over the rewrite rules, choosing the cheapest program by the cost model | Finishes in < 0.8 s with a node limit | Bench shows ≥ the Part 1 speed-up; evaluator 0 defects |
| 2.7 Join ordering | DP over the join graph, with estimates from `refs` and stats | Optimal order for ≤ 8 joins, greedy above that | Compared with brute force on small cases; cycles never above Part 1 |
| 2.8 Superoptimizer for hot fragments | Enumerate and verify short equivalent sequences offline, and ship them as rewrite rules | Each shipped rule passes the SMT check and fuzzing | 0 defects; measurable reduction on the corpus |

### Day 3: Robustness and generalizing to unseen workloads

| Task | Deliverable | DoD | Validation |
|---|---|---|---|
| 2.9 Schema generator | Random schemas: new tables, types and constraint mixes | Optimizer behavior does not depend on the example table names | Speed-up and 0 defects hold on 1,000 random schemas |
| 2.10 Stats steer cost only | Audit that stats are never used for correctness decisions | Code review plus tests | Evaluator runs with data that contradicts the stats: 0 defects |
| 2.11 Optimizer time profiling | Every pass linear or near-linear in program size | p99 < 0.5 s on 20,000-instruction programs | Timing benchmark in CI |
| 2.12 Learned cost model | Model trained on fuzzing cycle data, used only to rank rewrites already shown equivalent | Better rank accuracy than the analytical model | Held-out programs: higher speed-up, same 0 defects |

### Day 4: Use AI at scale, with checks

| Task | Deliverable | DoD | Validation |
|---|---|---|---|
| 2.13 Rule-proposer agent | Agent that reads slow programs and proposes rewrite rules | Proposed rules are only merged after the 2.3 and 2.4 checks pass | Merge log shows every merged rule passed |
| 2.14 Adversarial agent | Agent that writes programs and data meant to break each rule | Runs against every new rule | Finds the planted mutants; its findings become regression tests |
| 2.15 Profile mining | Cost breakdown per opcode across the corpus | Top-10 hotspots each addressed by a rule or documented as not addressed | Before/after bench table |
| 2.16 Logging | Every agent's prompts, sessions and results stored | Complete and unedited | Spot-check by sampling |

### Risks and mitigations

| Risk | Mitigation | Validated by |
|---|---|---|
| A rewrite is correct on the examples but wrong on other data | Evaluator with edge-case data; fuzzing; SMT checks | B2, B6, 2.3, 2.4 |
| Output-order rules misread | Order compared only when `SORT`/`TOPK` sets it; ties may permute | B4 tests, `drop_sort` mutant |
| Optimizer slower than 1 s | Time budget with fallback to the original | A6, G5 |
| The optimized program raises errors the original doesn't | Instructions that can error are never removed or moved speculatively | D1/D6 tests, `inject_error` mutant |
| Overfitting to the 8 examples | Hand-written corpus, random program and schema generators | B1, 2.2, 2.9 |
| The evaluator misses defects | Mutant suite must be caught 100% | G4 |
