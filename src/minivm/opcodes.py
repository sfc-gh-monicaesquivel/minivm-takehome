"""Opcode metadata used by the optimizer (from docs/instructions and docs/cycles.md)."""

# Element-wise instructions: one result per row, computed from that row only.
# Value is the base cycles per element (docs/cycles.md "String bytes").
ELEMENTWISE = {
    **{op: 1 for op in ("ADD", "SUB", "MUL", "NEG", "WRAP",
                        "EQ", "NE", "LT", "LE", "GT", "GE", "IS",
                        "AND", "OR", "NOT", "ISNULL", "NVL", "IF", "NULLIF", "NULLIFE",
                        "UPPER", "RTRIM", "TRIM", "LEFT", "SUBSTR", "LEN", "CAT")},
    **{op: 6 for op in ("DIV", "IDIV", "MOD")},
    **{op: 2 for op in ("TRUNC", "YEAR", "MONTH", "DAY", "DOW", "DATEADD", "DATEDIFF")},
}

# Element-wise ops that pay for string bytes of operands and result ("every other"
# row of the string-bytes table); comparisons pay the shorter operand, LEN its operand,
# and the NULL-handling ops pay nothing.
COMPARISONS = {"EQ", "NE", "LT", "LE", "GT", "GE", "IS"}
NO_BYTES = {"ISNULL", "NVL", "IF", "NULLIF", "NULLIFE"}

COLUMN_OPS = {"LOAD", "FILL", "IOTA", "IDX", "GATHER", "SLICE", "OUT"}
SORT_OPS = {"SORT", "TOPK"}
JOIN_OPS = {"NLJOIN", "HJOIN"}
GROUP_SET_OPS = {"GROUP", "GALL"}                       # produce a group set
GROUP_READERS = {"GID", "GFIRST", "GCOUNT", "GCOUNTV", "GSUM", "GMIN", "GMAX"}

ALL = set(ELEMENTWISE) | COLUMN_OPS | SORT_OPS | JOIN_OPS | GROUP_SET_OPS | GROUP_READERS


def is_elementwise(op):
    return op in ELEMENTWISE
