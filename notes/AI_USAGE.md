# AI usage

## Models and tools
| Tool | Model | Used for |
|---|---|---|
| Snowflake Cortex Code (desktop IDE agent) | claude-opus-5-5 | All of it: reading the assignment, planning, writing and testing the evaluator and optimizer, docs and git |

No other AI tools or models were used.

## Measured usage (`/stats`)
`/stats` is a Cortex Code chat command, so its numbers have to be pasted
here from the session; the agent can't run it itself.

<!-- Paste the output of /stats below this line, unedited. -->

> **TODO (Monica):** run `/stats` in the Cortex Code session and paste its output here.

| Measure | Value |
|---|---|
| Input tokens | _from /stats_ |
| Output tokens | _from /stats_ |
| Total tokens | _from /stats_ |
| Cost / credits | _from /stats_ |

## Agent's own estimates per work block (before measured numbers were available)
These are the agent's guesses, kept for the record; the measured numbers above
replace them.

| Block | Used for | Estimate |
|---|---|---|
| 1a | Reading the assignment, planning, repo setup | ~100k tokens |
| 1b | Evaluator design and implementation, data generator, mutants, tests | ~250k tokens |
| 1c | Evaluator scenario review, extra mutants and controls | ~80k tokens |
| 1d | Evaluator tiering and early stop, flow tests | ~90k tokens |
| 1e | Optimizer: profiling, dependency model, driver, D1-D4, bench, tests | ~400k tokens |
| 1f | ResourceWarning fix, results table for evaluate and bench | ~60k tokens |
| 1g | Optimizer D5 constraints, D6 filter before sort | ~150k tokens |
| 1h | Requirements check, unseen-schema program, #7 plan, self-join rewrite | ~120k tokens |
| 1i | NULL-key review, expected-file check, low-factor analysis, sort elimination | ~110k tokens |
| 1j | t04 NULLEQ review, D8 join algorithm choice | ~60k tokens |
| 1k | Commit, git history note, this file | ~20k tokens |
| | **Total (estimate)** | **~1.44M tokens** |

## Raw sessions
The raw, unedited session transcripts go in `ai-sessions/` (exported from
Cortex Code; the agent can't export them itself).
