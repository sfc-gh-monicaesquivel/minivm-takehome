"""Column types of registers, from the schema and the instruction semantics.

Used for cost estimates (string bytes) only. None means unknown.
"""
from . import ir

_STR_OUT = {"UPPER", "RTRIM", "TRIM", "LEFT", "SUBSTR", "CAT", "NULLIFE"}
_BOOL_OUT = {"EQ", "NE", "LT", "LE", "GT", "GE", "IS", "AND", "OR", "NOT", "ISNULL"}
_INT_OUT = {"LEN", "YEAR", "MONTH", "DAY", "DOW", "DATEDIFF", "IDIV", "MOD", "WRAP", "TRUNC",
            "IDX", "IOTA", "SORT", "TOPK", "GID", "GFIRST", "GCOUNT", "GCOUNTV"}


def infer(prog, schema):
    t = {}
    for ins in prog:
        op, a = ins.op, ins.args
        if op == "OUT":
            continue
        d = a[0]
        if op == "LOAD":
            tab, col = a[1].lower().split(".")
            try:
                t[d] = schema[tab].columns.get(col)
            except Exception:
                t[d] = None
        elif op in ("GATHER", "SLICE"):
            t[d] = t.get(a[1])
        elif op in _STR_OUT:
            t[d] = "STR"
        elif op in _BOOL_OUT:
            t[d] = "BOOL"
        elif op in _INT_OUT:
            t[d] = "INT"
        elif op in ir.JOIN_OPS:
            t[a[0]] = t[a[1]] = "INT"
        elif op == "FILL":
            t[d] = ir.literal_type(a[1])
        elif op in ("NVL", "NULLIF", "IF"):
            vals = a[2:] if op == "IF" else a[1:]
            ks = {t.get(x) if ir.is_register(x) else ir.literal_type(x) for x in vals} - {"NULL"}
            t[d] = ks.pop() if len(ks) == 1 else None
        elif op == "DATEADD":
            t[d] = "DATE"
        else:
            t[d] = None
    return t
