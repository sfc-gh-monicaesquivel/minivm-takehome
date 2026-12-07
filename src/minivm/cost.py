"""Per-instruction cycle estimates (docs/cycles.md), from estimated sizes.

Like sizes.py, only used to choose between rewrites that are already known to
be correct.
"""
from . import ir
from .opcodes import COMPARISONS, ELEMENTWISE, NO_BYTES

UNKNOWN_BYTES = 8


def string_bytes(prog, schema, types):
    """register -> estimated mean string bytes per value (0 for non-strings)."""
    b = {}

    def of(tok):
        if tok.startswith("'"):
            return len(tok) - 2
        if not ir.is_register(tok):
            return 0
        return b.get(tok, UNKNOWN_BYTES if types.get(tok) in (None, "STR") else 0)

    for ins in prog:
        op, a = ins.op, ins.args
        if op == "OUT":
            continue
        d = a[0]
        if op == "LOAD":
            t, c = a[1].lower().split(".")
            avg = 0
            try:
                cols = schema[t].stats.get("columns", {})
                for name, st in cols.items():
                    if name.lower() == c:
                        avg = float(st.get("avg_bytes", 0))
            except Exception:
                avg = UNKNOWN_BYTES if types.get(d) == "STR" else 0
            b[d] = avg if types.get(d) == "STR" else 0
        elif op in ("GATHER", "SLICE"):
            b[d] = of(a[1])
        elif op in ("UPPER", "RTRIM", "TRIM", "NULLIFE"):
            b[d] = of(a[1])
        elif op in ("NVL", "IF", "NULLIF"):
            b[d] = max(of(x) for x in a[1:])
        elif op == "CAT":
            b[d] = of(a[1]) + of(a[2])
        elif op == "LEFT":
            b[d] = min(of(a[1]), int(a[2]))
        elif op == "SUBSTR":
            b[d] = min(of(a[1]), int(a[3]))
        elif op == "FILL":
            b[d] = of(a[1])
        else:
            b[d] = 0
    return b


def elementwise_cost(ins, rows, sbytes):
    """Cycles of an element-wise instruction over `rows` elements."""
    op, a = ins.op, ins.args
    base = ELEMENTWISE[op]

    def of(tok):
        if tok.startswith("'"):
            return len(tok) - 2
        return sbytes.get(tok, 0) if ir.is_register(tok) else 0

    ops = a[1:]
    if op in NO_BYTES:
        per = base
    elif op in COMPARISONS:
        per = base + min(of(x) for x in ops)
    elif op == "LEN":
        per = base + of(ops[0])
    else:
        per = base + sum(of(x) for x in ops) + sbytes.get(a[0], 0)
    return 4 + rows * per


def gather_cost(rows):
    return 4 + rows
