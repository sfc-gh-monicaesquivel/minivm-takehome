"""D5: simplifications that the schema's constraints guarantee.

Constraints hold for every table set with the schema (the stats don't), so
these rewrites are correct on any data. Each one replaces an instruction by a
cheaper one with exactly the same result.

R1  SORT p, k1 ASC NF, ...  ->  IOTA p, k1
    when every key is a stored column of one table (a direct LOAD), the keys
    are a prefix of the table's `sorted` columns, all ASC, and each NF (or the
    column is not_null, so NULL placement can't matter). The rows are already
    in that order and SORT is stable, so the permutation is the identity.
R2  GATHER d, x, i  with  i = IOTA s  and  x the same length as s  ->  d is x
    (gathering positions 0..n-1 of an n-row column returns it unchanged).
R3  CMP d, r, lit  is TRUE on every row when r's column is not_null and its
    `check` bounds make the comparison true for every allowed value. Then
      IDX e, d    ->  IOTA e, d       (all positions)
      AND x, a, d ->  x is a          (a AND TRUE = a, NULL included)
    A nullable column keeps its filter: the original drops the NULL rows.
R4  NVL d, r, b  ->  d is r   when r's column is not_null.

R1 removes q0001's most expensive instruction (a SORT of `lines`, which the
schema says is stored sorted by l_order, l_no).
"""
import datetime as dt
from decimal import Decimal, InvalidOperation

from .. import ir
from ..deps import Graph, rename_sources
from ..facts import Facts
from ..ir import Instr

_FLIP = {"GT": "LT", "GE": "LE", "LT": "GT", "LE": "GE", "EQ": "EQ"}


def _value(tok, typ):
    """A literal or check bound as a comparable Python value, or None."""
    if tok is None:
        return None
    try:
        if typ in ("INT", "NUM"):
            if isinstance(tok, str) and (tok.startswith("'") or tok.startswith("#")):
                return None
            return Decimal(str(tok))
        if typ == "DATE":
            s = str(tok).strip("#")
            return dt.date.fromisoformat(s)
    except (InvalidOperation, ValueError):
        return None
    return None


def _always_true(op, lo, hi, lit):
    """Is `x op lit` true for every x in [lo, hi] (None = open side)?"""
    if op in ("GT", "GE"):
        return lo is not None and (lo > lit if op == "GT" else lo >= lit)
    if op in ("LT", "LE"):
        return hi is not None and (hi < lit if op == "LT" else hi <= lit)
    return False


def _true_columns(prog, f):
    """Registers that hold TRUE on every row (R3)."""
    true = set()
    for ins in prog:
        op, a = ins.op, ins.args
        if op in _FLIP and len(a) == 3:
            reg, lit, o = a[1], a[2], op
            if not ir.is_register(reg) and ir.is_register(lit):
                reg, lit, o = lit, reg, _FLIP[op]
            if not ir.is_register(reg) or ir.is_register(lit) or not f.not_null(reg):
                continue
            bounds = f.check(reg)
            if bounds is None:
                continue
            (lo, hi), typ = bounds
            lv = _value(lit, typ)
            if lv is None:
                continue
            if _always_true(o, _value(lo, typ), _value(hi, typ), lv):
                true.add(a[0])
        elif op == "AND" and all(x in true for x in a[1:]):
            true.add(a[0])
    return true


def _sort_is_identity(ins, g, f):
    keys = [ir.sort_key(k) for k in ins.args[1:]]
    tables = set()
    cols = []
    for reg, direction, nulls in keys:
        d = g.def_of(reg)
        if d is None or d.op != "LOAD" or direction != "ASC":
            return False
        t, c = d.args[1].lower().split(".")
        tables.add(t)
        cols.append(c)
        if nulls != "NF" and not f.not_null(reg):
            return False
    if len(tables) != 1 or f.schema is None:
        return False
    try:
        table = f.schema[tables.pop()]
    except KeyError:
        return False
    return table.sorted[:len(cols)] == cols


def run(prog, schema=None):
    g = Graph(prog)
    f = Facts(prog, schema)
    true = _true_columns(prog, f)
    alias = {}
    out = []
    iota_of = {}                                # register -> s, for IOTA register, s
    for ins in prog:
        ins = rename_sources(ins, alias)
        op, a = ins.op, ins.args
        if op == "SORT" and _sort_is_identity(ins, g, f):                       # R1
            ins = Instr("IOTA", [a[0], ir.sort_key(a[1])[0]], ins.line, ins.comment)
            op, a = ins.op, ins.args
        if op == "IOTA":
            iota_of[a[0]] = a[1]
        elif op == "GATHER" and a[2] in iota_of and f.same_space(a[1], iota_of[a[2]]):  # R2
            alias[a[0]] = a[1]
            continue
        elif op == "IDX" and a[1] in true:                                        # R3
            ins = Instr("IOTA", [a[0], a[1]], ins.line, ins.comment)
            iota_of[a[0]] = a[1]
        elif op == "AND" and len(a) == 3 and (a[1] in true or a[2] in true):      # R3
            keep = a[2] if a[1] in true else a[1]
            if ir.is_register(keep):
                alias[a[0]] = keep
                continue
        elif op == "NVL" and f.not_null(a[1]):                                    # R4
            alias[a[0]] = a[1]
            continue
        out.append(ins)
    return out
