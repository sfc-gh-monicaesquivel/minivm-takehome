# MiniVM take-home: optimizer + evaluator

Assignment: write `./optimize program.mini schema.json`, which rewrites a MiniVM
program so it costs fewer cycles while returning the same results, and
`./evaluate OPTIMIZER`, which finds defects in any optimizer.

- `docs/`: the MiniVM spec that came with the assignment
- `examples/`: the sample programs, data, schema and expected outputs
- `optimize`, `evaluate`: the entry points (currently the placeholders from the assignment)
- `notes/WORKLOG.md`: running log of decisions and progress
- `notes/AI_USAGE.md`: AI models used and rough token/spend
- `ai-sessions/`: raw, unedited AI session files
- `docs/PLAN.md`: task list and what I'd do with a few days and unlimited compute

`bin/minivm` isn't included (no binaries allowed). To run anything, put the
provided builds in `bin/`.

## Requirements
- `/bin/sh` and `python3` (3.8 or later, standard library only)
