# AI usage

## Models and tools
| Tool | Model | Used for |
|---|---|---|
| Snowflake Cortex Code (desktop IDE agent) | claude-opus-5-5 | All of it: reading the assignment, planning, writing and testing the evaluator and optimizer, docs and git |

No other AI tools or models were used.

## Measured usage
`/stats` is a chat command that wasn't available in this Cortex Code client
(it arrived as plain text). The numbers below are read directly from Cortex
Code's own session record,
`~/.snowflake/cortex/conversations/<project>/efd14093-cead-4aec-84ec-b137176ce0aa.json`
(field `responseMetadata.usage`), at the end of the session on 2026-12-07.

| Measure | Value | Notes |
|---|---|---|
| Orchestration model | claude-opus-5-5 | did all the work |
| Guardrail model | cygnal-qwen3-8b-032026 | small safety check Cortex Code runs per request (669 in / 6 out tokens on the last one) |
| Requests in the session | 39 | `requestCount` |
| Context size at the end | 571,841 input tokens (571,243 read from cache, 596 written, 2 uncached) | the last request's input; the record does not keep a running total |
| Daily estimated credits | **27.50** (of a 1,200 daily limit) | `snowwork_user_daily_estimated_credits`: per user per day, so it may include other Cortex Code sessions that day |

What the record does **not** contain: a cumulative token total for the session
(the history log has no per-request usage). So the best measured indicator of
spend is the **~27.5 estimated credits** for the day; total tokens are only
estimated below.

## Agent's own estimates per work block
These are the agent's guesses, kept for the record. With most input served
from cache (above), the token count is dominated by re-reading the growing
conversation on each request.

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
| 1l | README rewrite, validations, D9 TOPK, D13 foreign-key lookups | ~200k tokens |
| | **Total (estimate)** | **~1.64M tokens** |

## Raw sessions
In the delivered zip, `ai-sessions/` contains the raw, unedited session files,
copied byte for byte from Cortex Code's own store
(`~/.snowflake/cortex/conversations/<project>/`):
- `efd14093-cead-4aec-84ec-b137176ce0aa.history.jsonl`: the complete message
  history of the session (every prompt, response and tool call);
- `efd14093-cead-4aec-84ec-b137176ce0aa.json`: the session record, including
  the usage numbers above;
- `FDE-Take-Home-Assignment-Breakdown.chat.md`: a readable chat export, also
  committed to git.

The two raw files are listed in `.gitignore`: they are shipped in the zip but
kept out of the git repository.
