# MiniVM take-home: optimizer + evaluator

Assignment: write `./optimize program.mini schema.json`, which rewrites a MiniVM
program so it costs fewer cycles while returning the same results, and
`./evaluate OPTIMIZER`, which finds defects in any optimizer.

- `docs/`: the MiniVM spec that came with the assignment
- `examples/`: the sample programs, data, schema and expected outputs
- `optimize`: the optimizer (`src/minivm/optimizer.py`; rules in `src/minivm/passes/`)
- `evaluate`: finds defects in any optimizer (see below)
- `src/minivm/`: parser (`ir.py`), dependency model (`deps.py`), structural checks (`validate.py`),
  size/type/cost estimates (`sizes.py`, `types.py`, `cost.py`), schema loader, order analysis (`order.py`), result comparer
  (`compare.py`), data generator (`datagen.py`), evaluator driver (`evaluator.py`)
- `tests/`: unit tests, extra corpus programs (`tests/programs/`), one script per mutant/control (`tests/mutants/NAME.py`, reads a program from a file or stdin)
- `scripts/mutants.sh`: runner; loops over `tests/mutants/*.py` and reports which checks passed
- `notes/WORKLOG.md`: running log of decisions and progress
- `notes/AI_USAGE.md`: AI models used and token/spend (paste `/stats` output there)
- `notes/GIT_HISTORY.md`: commit-by-commit history generated from `git log`
- `ai-sessions/`: raw, unedited AI session files
- `docs/PLAN.md`: task list and what I'd do with a few days and unlimited compute

`bin/minivm` isn't included (no binaries allowed). To run anything, put the
provided builds in `bin/`.

## Requirements
- `/bin/sh` and `python3` (3.8 or later, standard library only)

## Usage
```sh
./evaluate ./optimize            # exit 0 = no defects found, 1 = defects; results table on stderr
./evaluate ./optimize -v --keep-going --seeds 50 --budget 110
python3 -m unittest discover tests
python3 scripts/bench.py         # results table: test, cycles, run times, factor per program
python3 scripts/profile.py examples/programs/q0001.mini   # costliest instructions
MINIVM_PASSES=dce,cse ./evaluate ./optimize              # test some rules on their own
sh scripts/mutants.sh            # PASS/FAIL per mutant (must be caught) and control (must not be)
sh scripts/mutants.sh drop_sort  # just one
python3 tests/mutants/drop_sort.py < examples/programs/q0007.mini   # see a mutation
```
