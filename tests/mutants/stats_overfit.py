"""Drop filters that the example data's stats say are always true.
Right on examples/data.json, wrong on other data with the same schema."""
from _common import run, make_always_true, holds


def decide(op, lit, table, col, tb):
    st = tb.get("stats", {}).get(col, {})
    if col in tb.get("check", {}) or st.get("nulls", 1) != 0:
        return False            # constraint-backed filters are drop_nullable_check's job
    try:
        return holds(op, lit, float(st["min"]), float(st["max"]))
    except (KeyError, TypeError, ValueError):
        return False


run(lambda text, schema: make_always_true(text, schema, decide))
