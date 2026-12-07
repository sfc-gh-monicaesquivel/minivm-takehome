"""Drop filters implied by a `check` constraint even though the column is nullable.
Only correct with not_null: the original filters out the NULL rows."""
from _common import run, make_always_true, holds


def decide(op, lit, table, col, tb):
    if col not in tb.get("check", {}) or col in tb.get("not_null", ()):
        return False
    lo, hi = tb["check"][col]
    return holds(op, lit, None if lo is None else float(lo), None if hi is None else float(hi))


run(lambda text, schema: make_always_true(text, schema, decide))
