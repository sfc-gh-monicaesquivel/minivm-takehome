"""D2: common-subexpression elimination.

Every MiniVM instruction is deterministic and has no side effect other than
OUT's result, so in SSA form two instructions with the same opcode and the same
operands compute the same value (or both fail on the same data). The later one
is removed and its users read the earlier one's result instead. Programs are
straight-line, so the earlier definition is always available at the later use.

Operands that are symmetric (ADD, MUL, EQ, NE, IS, AND, OR) are compared as
sets. Literals compare by their text, so `1.0` and `1.00` stay distinct, which
is conservative. Table and column names are compared case-insensitively, as
MiniVM does.
"""
from .. import ir
from ..deps import dest_slots, rename_sources

SYMMETRIC = {"ADD", "MUL", "EQ", "NE", "IS", "AND", "OR"}


def _key(ins):
    a = ins.args
    d = set(dest_slots(ins))
    operands = []
    for k, tok in enumerate(a):
        if k in d:
            continue
        if ins.op == "LOAD":
            tok = tok.lower()
        elif ir.literal_type(tok) is None and " " in tok:   # sort key: reg DIR NULLS
            parts = tok.split()
            tok = " ".join([parts[0]] + [p.upper() for p in parts[1:]])
        elif tok.upper() in ("NULL", "TRUE", "FALSE", "NULLEQ"):
            tok = tok.upper()
        operands.append(tok)
    if ins.op in SYMMETRIC and len(operands) == 2:
        operands = sorted(operands)
    if ins.op in ir.JOIN_OPS:
        # `HJOIN j, j, ...` holds only the right positions: a different value
        operands.append(a[0] == a[1])
    return (ins.op, tuple(operands))


def run(prog, schema=None):
    seen = {}
    mapping = {}
    out = []
    for ins in prog:
        ins = rename_sources(ins, mapping)
        if ins.op == "OUT":
            out.append(ins)
            continue
        key = _key(ins)
        prev = seen.get(key)
        if prev is not None:
            for k in dest_slots(ins):
                mapping[ins.args[k]] = prev.args[k]
            continue
        seen[key] = ins
        out.append(ins)
    return out
