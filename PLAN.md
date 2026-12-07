# Plan

Two parts:
1. **Task list:** what has to be built for `./optimize` and `./evaluate` in this take-home (2–3 hours).
2. **A few days with unlimited compute and tokens:** how I'd take it further.

Guiding principle: **correctness before speed.** A rewrite that silently changes
results is worse than no rewrite. So the evaluator is built first, and every
optimization pass is checked against it before it's enabled.

---

## Part 1: Take-home task list

### A. Foundations
- [ ] A1. Wrappers: `optimize` and `evaluate` stay `/bin/sh` scripts that
      `exec python3 src/...`. Standard library only, no build step, no binaries.
- [ ] A2. Parser for `.mini` programs: comments (`;`), opcodes, registers,
      literals (INT, NUM, STR, DATE, NULL), table.column refs, sort keys.
- [ ] A3. Printer that turns the IR back into a valid program. Round-trip test:
      parse → print → minivm gives identical rows and cycles on every example.
- [ ] A4. Opcode table: for each opcode, which operands are outputs and which are
      inputs, element-wise or not, and whether it can error (DIV by zero, type errors).
- [ ] A5. Schema loader: tables, column types, `key`, `not_null`, `refs`,
      `check`, `sorted`, `stats`.
- [ ] A6. Fallback: if parsing or any pass fails, or the time budget (≈0.8 s)
      runs out, print the original program unchanged. The 1 s limit and
      correctness are never put at risk.

### B. Evaluator (`./evaluate OPTIMIZER`), built before the optimizer
- [ ] B1. Test corpus: `examples/programs/*.mini`, plus any extra programs
      under `tests/programs/`.
- [ ] B2. Data generator that satisfies the constraints in `examples/schema.json`:
  - [ ] Respect `key` (unique, not null), `not_null`, `refs` (generate parent
        tables first and pick child values from the parent key), `check`
        bounds, and `sorted` (sort the rows after generating them).
  - [ ] Target edge cases: empty tables, 1-row tables, all-NULL nullable
        columns, heavy duplicates, boundary values of `check` ranges,
        empty strings, trailing spaces, mixed case, NUM scale variants
        (`1.0` vs `1.00`), dates around month and year ends, and values
        near the literals used in the program.
  - [ ] Mix in the real `examples/data.json` and small mutations of it.
  - [ ] Seeded randomness, so every defect can be reproduced.
- [ ] B3. Differential runner: for each program and dataset, run the original
      and the optimized program through `bin/minivm`.
  - [ ] Original errors → skip ("anything goes").
  - [ ] Optimizer crashes, times out (>1 s), or prints an invalid program → defect.
  - [ ] Optimized errors when the original didn't → defect.
- [ ] B4. Result comparer:
  - [ ] Same `ncols`.
  - [ ] Rows compared as a multiset, unless the original's output order is
        fixed by `SORT` or `TOPK` reaching `OUT`. In that case compare in order,
        but allow ties to appear in any order.
  - [ ] Numbers equal within 1e-6 relative. NUM strings are parsed as decimals.
        NULL matches only NULL.
- [ ] B5. Budget: run in parallel, stop at ≈110 s, exit non-zero on the first
      confirmed defect, and print a minimal reproduction (program, seed, diff).
- [ ] B6. Self-test with deliberately broken optimizers in `tests/mutants/`,
      each of which `./evaluate` must flag:
      drop a filter, drop a `SORT`, swap `GT`→`GE`, drop `NVL`, change
      `HJOIN` operand order, return a program that errors, and sleep 2 s.
      Also check that `cat` (the identity optimizer) exits 0.

### C. Benchmark tooling
- [ ] C1. `scripts/bench.sh`: for every example, print original cycles,
      optimized cycles, speed-up, rows-match against `examples/expected/`,
      and optimizer runtime.
- [ ] C2. Record the results in `notes/WORKLOG.md` after each pass is added.

### D. Optimization passes (safest first; each one checked by the evaluator before it's enabled)
- [ ] D1. **Dead-code elimination:** work backward from `OUT` and drop every
      instruction whose result is never used. Only drop instructions that can't
      raise an error, or whose error would make the original fail anyway.
      This one pass removes most of the unused `GATHER`s (q0001 gathers 14
      columns and outputs 4).
- [ ] D2. **Copy and common-subexpression elimination:** identical
      instructions on identical inputs are computed once, and duplicate
      `LOAD`s are merged.
- [ ] D3. **GATHER folding:** `GATHER(GATHER(x, i), j)` becomes
      `GATHER(x, GATHER(i, j))`. That gathers the index once instead of every column.
- [ ] D4. **Late materialization:** carry row-index vectors through filters
      and joins, and gather only the columns that are actually used, at the
      latest point.
- [ ] D5. **Constraint-based simplification:**
  - [ ] Remove filters that are always true under `check` or `not_null`
        (e.g. `GE qty, 1` when `check l_qty: [1, …]`).
  - [ ] Remove `NVL`/`ISNULL` on columns that are `not_null`.
  - [ ] Remove a `SORT` whose keys match the table's `sorted` order when it's
        applied directly to the loaded rows.
- [ ] D6. **Filter pushdown:** move the selection (`IDX`+`GATHER`) below
      `SORT` and below joins, onto the side that owns the predicate's columns.
- [ ] D7. **Sort postponement:** move a `SORT` that sets the output order
      to after the filters and joins, so it sorts fewer rows. Joins must keep
      the order that's needed, or the sort keys must be re-applied at the end.
- [ ] D8. **Join improvements:**
  - [ ] Choose the `HJOIN` build/probe side using stats, where the output
        order isn't needed.
  - [ ] Replace `NLJOIN` with `HJOIN` for equality conditions.
  - [ ] Remove joins whose only effect is a check that a match exists,
        when `refs` + `not_null` guarantee every row matches and the joined
        table's columns are never used.
- [ ] D9. **Cheaper equivalents:** use `TOPK` instead of `SORT`+`SLICE`,
      simplify expressions (`x AND TRUE`, `NOT NOT x`), constant-fold
      literals, and prefer operations that touch fewer string bytes (the cost
      model charges per byte).
- [ ] D10. **Cost model in the optimizer:** estimate cycles from `stats`
      (row counts, selectivity from histograms and `common`, `avg_bytes`) and
      apply a rewrite only when the estimate goes down.

### E. Deliverables
- [ ] E1. Commit after each step, with the work log updated.
- [ ] E2. `notes/AI_USAGE.md` kept up to date with models and tokens/spend.
- [ ] E3. Raw AI session files in `ai-sessions/`, unedited.
- [ ] E4. Final check on a fresh clone: `./optimize` and `./evaluate` run as
      is once a `bin/minivm` build is added; no binaries are in the repo.

### Definition of done
- `./evaluate ./optimize` exits 0, and `./evaluate` exits non-zero on every mutant.
- Every example matches its expected rows, with a noticeably lower cycle count.
- The optimizer runs in under 1 s per program.

---

## Part 2: A few days with unlimited compute and tokens

### Day 1: Make correctness something I can rely on
- **Reference interpreter in Python**, cross-checked against `bin/minivm` on
  millions of random programs. It gives (a) a fast in-process evaluator,
  (b) exact cycle counts inside the optimizer, and (c) a precise reading of
  NULL, type and error behavior.
- **Random program generator:** well-typed programs built from SQL-like
  templates (filter, join, group, sort, top-k, string and date expressions),
  to test passes beyond the 8 examples.
- **Large-scale differential fuzzing:** run every pass against millions of
  (program, dataset) pairs across many cores, with automatic shrinking of
  failing cases (delta debugging on both the program and the data).
- **Formal checks where they're cheap:** prove the local rewrite rules
  (predicate simplifications, constraint-based removals) with an SMT solver
  (Z3) over NULL-aware, three-valued logic.

### Day 2: Optimize with a proper query-planner design
- **Lift programs into a relational plan:** scan, filter, project, join,
  group, sort, limit. Optimize at that level, then generate MiniVM code back.
  This is how real optimizers work, and it makes pushdown, join reordering
  and projection pruning systematic rather than pattern-by-pattern.
- **Equality saturation (e-graphs)** over the rewrite rules, choosing the
  cheapest program with the exact cycle cost model and the schema stats.
- **Join ordering** with dynamic programming over the join graph, using
  `refs` constraints for cardinality estimates (an FK join keeps the child's
  row count).
- **Search-based superoptimization** for the hottest small fragments: use
  compute to enumerate short equivalent instruction sequences and verify them.

### Day 3: Robustness and generalizing to unseen workloads
- **Hidden-test mindset:** generate schemas that differ from the example
  (new tables, types, constraint combinations), so the passes don't overfit
  to `orders/lines/products/categories`.
- **Data-independent wins first.** Stats describe only one dataset, but
  results must be correct on any data with the schema. So stats steer cost
  choices only, never correctness.
- **Optimizer time profiling** to stay well under 1 s on 20,000-instruction
  programs (passes that are linear in program size, caching, early exit).
- **Learned cost and selectivity models** trained on fuzzing runs, used only
  to rank alternatives that have already been proven equivalent.

### Day 4: Use AI at scale, with checks
- Use several agents in parallel: one proposes new rewrite rules from slow
  programs, one tries to break each rule (adversarial data and programs), and
  only rules that pass the fuzzing gate are merged.
- Mine the cycle profiles of many programs for the instructions that cost
  most, and focus work there.
- Keep every agent session, prompt and result logged for review.

### Risks and how I'd handle them
| Risk | Mitigation |
|---|---|
| A rewrite is correct on the examples but wrong on other data | Evaluator plus fuzzing with edge-case data; checks for local rules |
| Output-order rules misread | Compare as a multiset unless `SORT`/`TOPK` sets the order; mutant tests |
| Optimizer slower than 1 s | Time budget with fallback to the original program |
| The optimized program raises errors the original doesn't | Only remove or move instructions that can't error; the evaluator treats new errors as defects |
| Overfitting to the 8 examples | Random program and schema generators |
