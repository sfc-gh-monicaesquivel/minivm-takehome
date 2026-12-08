# MiniVM take-home: optimizer + evaluator

- **`./optimize program.mini schema.json`** prints a rewritten MiniVM program that
  returns the same results in fewer cycles.
- **`./evaluate OPTIMIZER`** checks any optimizer with that interface: it exits `0`
  if it finds no defects and `1` if it finds any.

Both are plain `sh` wrappers around Python 3 (standard library only).

---

## 1. Setup (once)

1. **Python 3.8 or later** (`python3 --version`). Nothing to install.
2. **Put the MiniVM builds in `bin/`.** They aren't in this repo, because the
   assignment forbids binaries. Copy the `bin/` folder from the assignment bundle
   so that `bin/minivm` and the `bin/minivm-<os>-<arch>` builds are there.
3. **Check it works:**
   ```sh
   bin/minivm examples/programs/q0007.mini examples/data.json
   ```
   ```text
   {"ncols":3,"rows":[[10,"469.88"," shipped"],[14,"398.83"," open"],[5,"56.70"," shipped"]],"cycles":2596}
   ```

All commands below are run from this folder (the one containing `optimize`).

---

## 2. Run one program

### 2a. Optimize it
```sh
./optimize examples/programs/q0007.mini examples/schema.json > /tmp/q0007.opt.mini
```
It prints only the optimized program. The first lines of `/tmp/q0007.opt.mini`:
```text
LOAD r1, orders.o_id
LOAD r3, orders.o_date
LOAD r4, orders.o_amt
LOAD r6, orders.o_status
LOAD r7, orders.o_note
YEAR __f0, r3
EQ __f1, __f0, 2023
MONTH __f2, r3
EQ __f3, __f2, 7
AND __f4, __f1, __f3
IDX __f5, __f4
GATHER __f6, r4, __f5
GATHER __f7, r1, __f5
SORT __f8, __f6 DESC NL, __f7 ASC NF
...
OUT r40, r43, r47
```
Here the filter (July 2023) now runs **before** the sort. The original sorted
every order first.

### 2b. Compare original and optimized
```sh
bin/minivm examples/programs/q0007.mini examples/data.json
bin/minivm /tmp/q0007.opt.mini          examples/data.json
```
```text
{"ncols":3,"rows":[[10,"469.88"," shipped"],[14,"398.83"," open"],[5,"56.70"," shipped"]],"cycles":2596}
{"ncols":3,"rows":[[10,"469.88"," shipped"],[14,"398.83"," open"],[5,"56.70"," shipped"]],"cycles":642}
```
The rows are the same and the cycles go from 2,596 to 642.

### 2c. Benchmark one program (quick: example data only)
```sh
python3 scripts/bench.py --programs examples/programs/q0007.mini
```
```text
bench: results per program (example data)
program  test  runs  orig cycles  opt cycles  orig run ms  opt run ms  factor  opt ms
-------  ----  ----  -----------  ----------  -----------  ----------  ------  ------
q0007    PASS     1         2596         642         11.3        11.7   4.04x     125
1 PASS; cycles factor geometric mean 4.04x, min 4.04x, max 4.04x; run time 11 ms -> 12 ms total
```

### 2d. Evaluate one program (thorough: 176 datasets, about 2 seconds)
```sh
./evaluate ./optimize --programs examples/programs/q0007.mini
```
```text
evaluate: results per program (cycles and run times on the example data)
program  test  runs  orig cycles  opt cycles  orig run ms  opt run ms  factor  opt ms
-------  ----  ----  -----------  ----------  -----------  ----------  ------  ------
q0007    PASS   176         2596         642         13.2        11.9   4.04x     103
1 PASS; cycles factor geometric mean 4.04x, min 4.04x, max 4.04x; run time 13 ms -> 12 ms total
checked 176 runs (91 with non-empty results), skipped 0 (original errored), 0 defect(s), 3.0s
tiers run: optimizer > static > data:real > data:empty > data:single > data:small > data:nulls > data:dupes > data:boundary > data:wide
```
Exit status `0`: no defects.

`--programs` takes a single `.mini` file or a folder, and can be repeated. A
program can bring its own tables: `NAME.schema.json` and `NAME.data.json` next to
`NAME.mini` are used instead of the example ones (see `tests/programs/u01_emp_dept.*`).

---

## 3. Run the 8 programs provided with the assignment

### 3a. Benchmark (about 2 seconds)
```sh
python3 scripts/bench.py --programs examples/programs
```
```text
bench: results per program (example data)
program  test  runs  orig cycles  opt cycles  orig run ms  opt run ms  factor  opt ms
-------  ----  ----  -----------  ----------  -----------  ----------  ------  ------
q0001    PASS     1        13766        2621          6.8         6.7   5.25x      71
q0002    PASS     1         3617        3507          9.3         7.0   1.03x      69
q0003    PASS     1         8562        7842          6.8         8.1   1.09x      68
q0004    PASS     1        18442       10574          9.9         6.7   1.74x      75
q0005    PASS     1         5518        4363          6.4         6.6   1.26x      68
q0006    PASS     1         6338        2159          7.6         6.2   2.94x      61
q0007    PASS     1         2596         642          9.0         7.4   4.04x      61
q0008    PASS     1         1524        1249          6.6         7.0   1.22x      63
8 PASS; cycles factor geometric mean 1.93x, min 1.03x, max 5.25x; run time 62 ms -> 56 ms total
```

### 3b. Evaluate (about 15–35 seconds)
```sh
./evaluate ./optimize --programs examples/programs
```
```text
evaluate: results per program (cycles and run times on the example data)
program  test  runs  orig cycles  opt cycles  orig run ms  opt run ms  factor  opt ms
-------  ----  ----  -----------  ----------  -----------  ----------  ------  ------
q0001    PASS   176        13766        2621         10.6        10.6   5.25x     134
q0002    PASS   176         3617        3507         10.5        10.3   1.03x     142
q0003    PASS   176         8562        7842         11.4        10.9   1.09x     123
q0004    PASS   176        18442       10574         11.7        12.0   1.74x     144
q0005    PASS   176         5518        4363         10.1        10.4   1.26x     133
q0006    PASS   176         6338        2159         11.1        11.6   2.94x     113
q0007    PASS   176         2596         642         10.3        10.6   4.04x     131
q0008    PASS   176         1524        1249         11.4        12.5   1.22x     107
8 PASS; cycles factor geometric mean 1.93x, min 1.03x, max 5.25x; run time 87 ms -> 89 ms total
checked 1408 runs (829 with non-empty results), skipped 0 (original errored), 0 defect(s), 32.4s
tiers run: optimizer > static > data:real > data:empty > data:single > data:small > data:nulls > data:dupes > data:boundary > data:wide
```

---

## 4. Run all tests

### 4a. Everything in one command (about 6–8 minutes)
```sh
sh scripts/run_all_tests.sh
```
It runs four checks and exits `0` only if all pass:
1. unit tests;
2. the benchmark on all 26 programs;
3. the evaluator on all 26 programs;
4. the mutant suite.

The output, with the benchmark table shortened:
```text
== 1/4 unit tests
Ran 103 tests in 45.804s

OK
PASS  unit tests   Ran 103 tests in 45.804s
== 2/4 benchmark (scripts/bench.py)
bench: results per program (example data)
program               test  runs  orig cycles  opt cycles  orig run ms  opt run ms  factor  opt ms
--------------------  ----  ----  -----------  ----------  -----------  ----------  ------  ------
q0001                 PASS     1        13766        2621          7.3         6.6   5.25x      70
...
t17_gid_ne            PASS     1          750         750          6.8         6.9   1.00x      61
u01_emp_dept          PASS     1          430         247          6.6         6.7   1.74x      66
26 PASS; cycles factor geometric mean 1.48x, min 1.00x, max 5.25x; run time 180 ms -> 176 ms total
PASS  benchmark    26 PASS; cycles factor geometric mean 1.48x, min 1.00x, max 5.25x; run time 180 ms -> 176 
== 3/4 evaluator (./evaluate ./optimize)
checked 4557 runs (2877 with non-empty results), skipped 19 (original errored), 0 defect(s), 61.0s
tiers run: optimizer > static > data:real > data:empty > data:single > data:small > data:nulls > data:dupes > data:boundary > data:wide
PASS  evaluator    checked 4557 runs (2877 with non-empty results), skipped 19 (original errored), 0 defect(s
== 4/4 mutant suite (scripts/mutants.sh)
25 passed, 0 failed
PASS  mutants      25 passed, 0 failed

ALL CHECKS PASSED
```
`QUICK=1 sh scripts/run_all_tests.sh` skips the mutant suite and takes about 1–2 minutes.

### 4b. The same checks one at a time
| Check | Command | Time | Passes when |
|---|---|---|---|
| Unit tests | `python3 -m unittest discover tests` | ~40 s | `OK` |
| Benchmark, all 26 programs | `python3 scripts/bench.py` | ~3 s | every row `PASS`, none slower |
| Evaluator, all 26 programs | `./evaluate ./optimize` | ~60–80 s (limit 120 s) | `0 defect(s)`, exit `0` |
| Mutant suite | `sh scripts/mutants.sh` | ~4–5 min | `25 passed, 0 failed` |
| Opcode coverage of the corpus | `python3 scripts/coverage.py` | <1 s | `57/57 opcodes used` |
| One mutant | `sh scripts/mutants.sh drop_sort` | seconds | `PASS` |

The 26 programs are the 8 provided ones (`examples/programs/`) plus 18 written for
this work (`tests/programs/`). Some of those were made to be hard or impossible to
speed up, which is why the geometric mean over all of them is lower than over
the 8 provided ones (1.93×).

---

## 5. Reading the results table

| Column | Meaning |
|---|---|
| `program` | the program's name |
| `test` | `PASS`; `FAIL (tier)`; `stopped` (a defect in another program ended the run first); or `partial` (the time budget ran out) |
| `runs` | datasets compared; `+N skip` = datasets where the **original** program errors, so anything goes |
| `orig cycles` / `opt cycles` | cycles on the example data (what the assignment measures) |
| `orig run ms` / `opt run ms` | wall-clock time of `bin/minivm`, median of 3. About 6–8 ms for both, because starting the process dominates on these small tables; cycles are the meaningful measure. |
| `factor` | original ÷ optimized cycles |
| `opt ms` | how long `./optimize` took on that program (limit 1,000 ms) |

**What a failure looks like.** This is a deliberately broken optimizer that drops a
filter (`tests/mutants/drop_filter.py`):
```sh
./evaluate ./my_broken_optimizer --programs examples/programs
```
```text
program  test              runs  orig cycles  opt cycles  ...  factor
q0001    FAIL (data:real)     1        13766       16622  ...   0.83x
q0002    FAIL (data:real)     1         3617       23209  ...   0.16x
...
q0006    stopped              1         6338        6338  ...   1.00x
...
7 FAIL, 1 stopped; cycles factor geometric mean 0.67x, min 0.16x, max 1.00x; ...
checked 8 runs (1 with non-empty results), skipped 0 (original errored), 7 defect(s), 0.9s
tiers run: optimizer > static > data:real
DEFECT examples/programs/q0007.mini: [tier data:real] results differ on real (ordered): row count differs: expected 3, got 5
  reproduce: bin/minivm /var/folders/.../examples_programs_q0007.mini.opt.mini .../examples/data.json
...
```
Exit status `1`. Every `DEFECT` line says what differs, and gives a `reproduce:`
command for that dataset.

### How the evaluator checks
It runs its checks in tiers, cheapest first, and stops at the first tier that
finds a defect:
1. **optimizer:** crashes, no output, or more than 1 s;
2. **static:** the optimized program is malformed;
3. **data**, then one tier per dataset kind: the real data, then generated
   datasets that obey the schema's constraints (empty, single, small, nulls,
   dupes, boundary, wide).

**What counts as a defect:**
- **row order:** only enforced when the program's `SORT`/`TOPK` sets it, and tied rows may come in any order;
- **numbers:** must agree within 1e-6 relative;
- **errors:** if the original errors on a dataset, anything goes.

---

## 6. Other useful commands
```sh
python3 scripts/profile.py examples/programs/q0001.mini        # costliest instructions of a program
MINIVM_PASSES=dce,cse ./evaluate ./optimize                    # test only some optimizer rules
MINIVM_DEBUG=1 ./optimize examples/programs/q0001.mini examples/schema.json   # log rules that were skipped
python3 tests/mutants/drop_sort.py < examples/programs/q0007.mini            # see what a mutant does
./evaluate ./optimize -v --keep-going --seeds 50 --budget 110                # more datasets, report all defects
```

---

## 7. What's in the repo
| Path | Contents |
|---|---|
| `optimize`, `evaluate` | the two entry points (`sh` wrappers) |
| `src/minivm/optimizer.py`, `src/minivm/passes/` | the optimizer and its rewrite rules (one file per rule) |
| `src/minivm/evaluator.py`, `datagen.py`, `compare.py`, `order.py` | the evaluator: driver, data generator, result comparer, order analysis |
| `src/minivm/deps.py`, `facts.py`, `validate.py`, `ir.py` | dependency model, schema facts, structural checks, parser |
| `src/minivm/sizes.py`, `types.py`, `cost.py`, `report.py` | size, type and cost estimates; the results table |
| `tests/` | unit tests (`test_validation.py`: expected files, opcode table, coverage, cost model), 18 extra programs (`tests/programs/`), one script per mutant (`tests/mutants/`) |
| `scripts/` | `run_all_tests.sh`, `bench.py`, `mutants.sh`, `coverage.py`, `profile.py` |
| `docs/` | the MiniVM spec from the assignment, and `PLAN.md` (task list and the few-days plan) |
| `examples/` | the provided programs, data, schema and expected outputs |
| `notes/` | `WORKLOG.md` (decisions and progress), `AI_USAGE.md` (models, tokens, credits), `GIT_HISTORY.md` |
| `ai-sessions/` | raw, unedited AI session files (`.json`, `.history.jsonl`: in the zip, not in git) and a readable chat export |
