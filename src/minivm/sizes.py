"""Row-count estimates for registers, from the schema's stats.

Only used to decide whether a rewrite is worth applying (a cost decision),
never to decide whether it is correct: the result must be right on any data
with the schema, and the stats describe only one dataset.
"""
from . import ir
from .deps import dests, sources
from .opcodes import ELEMENTWISE

DEFAULT_ROWS = 1000
FILTER_SELECTIVITY = 0.5

# element-wise ops that keep a key's distinct values roughly as they are
_KEY_PRESERVING = {"UPPER", "RTRIM", "TRIM", "NULLIFE", "NVL", "LEFT", "SUBSTR"}


def _table(schema, name):
    try:
        return schema[name] if schema else None
    except KeyError:
        return None


def table_rows(schema, table):
    t = _table(schema, table)
    try:
        return max(1, int(t.stats.get("rows", DEFAULT_ROWS))) if t else DEFAULT_ROWS
    except Exception:
        return DEFAULT_ROWS


def _distinct(schema, origin, rows):
    """Distinct values of a stored column (from stats), capped by `rows`."""
    if not origin:
        return None
    t = _table(schema, origin[0])
    if t is None:
        return None
    if [origin[1]] == t.key:
        return rows
    cols = (t.stats or {}).get("columns", {})
    for name, st in cols.items():
        if name.lower() == origin[1] and st.get("distinct"):
            return max(1, min(rows, int(st["distinct"])))
    return None


def estimate(prog, schema):
    """register -> estimated number of values (rows of a column, groups of a group set)."""
    n = {}
    origin = {}                                   # register -> (table, column) it was read from
    rows_of_group = {}

    def size(r):
        return n.get(r, DEFAULT_ROWS)

    def distinct(r):
        d = _distinct(schema, origin.get(r), size(r))
        return d if d is not None else max(1, size(r) // 2)

    for ins in prog:
        op, a = ins.op, ins.args
        srcs = sources(ins)
        ds = dests(ins)
        if op == "OUT":
            continue
        if op == "LOAD":
            t, c = a[1].lower().split(".")
            n[a[0]] = table_rows(schema, t)
            origin[a[0]] = (t, c)
        elif op in ELEMENTWISE:
            n[a[0]] = size(srcs[0]) if srcs else 1
            if op in _KEY_PRESERVING and srcs and srcs[0] in origin:
                origin[a[0]] = origin[srcs[0]]
        elif op in ("FILL", "IOTA"):
            n[a[0]] = size(a[-1])
        elif op == "IDX":
            n[a[0]] = max(1, int(size(a[1]) * FILTER_SELECTIVITY))
        elif op == "GATHER":
            n[a[0]] = size(a[2])
            if a[1] in origin:
                origin[a[0]] = origin[a[1]]
        elif op == "SLICE":
            n[a[0]] = min(size(a[1]), int(a[2]))
            if a[1] in origin:
                origin[a[0]] = origin[a[1]]
        elif op == "SORT":
            n[a[0]] = size(srcs[0])
        elif op == "TOPK":
            n[a[0]] = min(size(srcs[0]), int(a[1]))
        elif op in ir.JOIN_OPS:
            left, right = a[2], a[3]
            d = max(distinct(left), distinct(right))
            v = max(1, size(left) * size(right) // d)
            for r in ds:
                n[r] = v
        elif op == "GROUP":
            rows_of_group[a[0]] = size(srcs[0])
            n[a[0]] = distinct(srcs[0]) if len(srcs) == 1 else max(1, size(srcs[0]) // 2)
        elif op == "GALL":
            rows_of_group[a[0]] = size(a[1])
            n[a[0]] = 1
        elif op == "GID":
            n[a[0]] = rows_of_group.get(a[1], DEFAULT_ROWS)
        else:                                     # GFIRST and the aggregates: one per group
            n[a[0]] = size(a[1])
    return n
