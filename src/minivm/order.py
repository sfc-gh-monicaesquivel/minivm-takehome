"""Output-order analysis.

The task says row order matters only if the input program specifies it. In
MiniVM the only way to specify an order is SORT/TOPK; the order then survives
order-preserving steps (GATHER through the sort positions, IDX filters, the
left side of a join, SLICE, GROUP's first-appearance numbering, element-wise
ops).

We make that explicit by instrumenting a copy of the original program. Every
SORT/TOPK also computes, for each sorted row, its dense rank over the sort keys
(ties share a rank), and that rank is carried through the order-preserving
instructions as a shadow column. If a rank shadow reaches OUT, it is appended
as an extra output column, so the comparator knows the required order and which
rows are ties (and may appear in any order among themselves).

Instructions that do not preserve order (e.g. gathering through a join's right
positions, or an unrelated reordering) simply drop the shadow; the output is
then compared as a multiset.
"""
from typing import Dict, List, Optional, Tuple

from . import ir
from .ir import Instr

ELEMENTWISE = {
    "ADD", "SUB", "MUL", "DIV", "IDIV", "MOD", "NEG", "WRAP", "TRUNC",
    "EQ", "NE", "LT", "LE", "GT", "GE", "IS", "AND", "OR", "NOT", "ISNULL",
    "NVL", "IF", "NULLIF", "NULLIFE",
    "UPPER", "RTRIM", "TRIM", "LEFT", "SUBSTR", "LEN", "CAT",
    "YEAR", "MONTH", "DAY", "DOW", "DATEADD", "DATEDIFF",
}
AGGREGATES = {"GCOUNT", "GCOUNTV", "GSUM", "GMIN", "GMAX", "GFIRST"}


class Shadow:
    """Rank shadow of a register: `reg` holds one dense rank per element."""
    def __init__(self, reg: str, cut: bool):
        self.reg = reg
        self.cut = cut          # True if a TOPK/SLICE truncated the sorted rows


class OrderInfo:
    def __init__(self, program: str, ordered: bool, cut: bool, ncols: int):
        self.program = program  # instrumented program text
        self.ordered = ordered  # output order is specified by the program
        self.cut = cut          # the ordered output was truncated (TOPK/SLICE)
        self.ncols = ncols      # original number of OUT columns


def instrument(text: str) -> OrderInfo:
    prog = ir.parse(text)
    out: List[Instr] = []
    shadow: Dict[str, Shadow] = {}      # register -> rank shadow
    mono: Dict[str, bool] = {}          # position register is increasing
    counter = [0]

    def fresh() -> str:
        counter[0] += 1
        return f"__ev{counter[0]}"

    def emit(op, *args):
        out.append(Instr(op, list(args)))

    def first_shadow(regs) -> Optional[Shadow]:
        for r in regs:
            if r in shadow:
                return shadow[r]
        return None

    def rank_after_sort(pos: str, keys: List[str], cut: bool) -> Shadow:
        """Emit code computing the dense rank of each element of `pos`."""
        prev = first_shadow(keys)
        sorted_keys = []
        for k in keys:
            t = fresh()
            emit("GATHER", t, k, pos)
            sorted_keys.append(t)
        if prev is not None:            # a stable re-sort keeps the old order among ties
            t = fresh()
            emit("GATHER", t, prev.reg, pos)
            sorted_keys.append(t)
            cut = cut or prev.cut
        g, r = fresh(), fresh()
        emit("GROUP", g, *sorted_keys)
        emit("GID", r, g)
        return Shadow(r, cut)

    for ins in prog:
        op, a = ins.op, ins.args
        if op == "OUT":
            sh = first_shadow([x for x in a if ir.is_register(x)])
            if sh is not None:
                out.append(Instr("OUT", a + [sh.reg]))
                return OrderInfo(ir.render(out), True, sh.cut, len(a))
            out.append(ins)
            return OrderInfo(ir.render(out), False, False, len(a))

        out.append(ins)
        new_shadow: Optional[Shadow] = None
        dsts = ir.dests(ins)

        if op in ("SORT", "TOPK"):
            keys = [ir.sort_key(k)[0] for k in (a[1:] if op == "SORT" else a[2:])]
            new_shadow = rank_after_sort(a[0], keys, cut=(op == "TOPK"))
            mono[a[0]] = False
        elif op == "GATHER":
            d, s, i = a
            if i in shadow:
                new_shadow = shadow[i]
            elif s in shadow and mono.get(i):
                t = fresh()
                emit("GATHER", t, shadow[s].reg, i)
                new_shadow = Shadow(t, shadow[s].cut)
            mono[d] = bool(mono.get(i)) and bool(mono.get(s))
        elif op == "IDX":
            d, s = a
            if s in shadow:
                t = fresh()
                emit("GATHER", t, shadow[s].reg, d)
                new_shadow = Shadow(t, shadow[s].cut)
            mono[d] = True
        elif op == "SLICE":
            d, s, n = a
            if s in shadow:
                t = fresh()
                emit("SLICE", t, shadow[s].reg, n)
                new_shadow = Shadow(t, True)
            mono[d] = bool(mono.get(s))
        elif op in ir.JOIN_OPS:
            li, ri, lk = a[0], a[1], a[2]
            if li != ri and lk in shadow:
                t = fresh()
                emit("GATHER", t, shadow[lk].reg, li)
                sh = Shadow(t, shadow[lk].cut)
                shadow[li] = sh
                shadow[ri] = sh
            else:
                shadow.pop(li, None)
                shadow.pop(ri, None)
            mono[li] = li != ri
            mono[ri] = False
            continue
        elif op == "GROUP":
            sh = first_shadow(a[1:])
            if sh is not None:
                f, t = fresh(), fresh()
                emit("GFIRST", f, a[0])
                emit("GATHER", t, sh.reg, f)
                # the group set's shadow describes the per-group columns;
                # the row-level shadow (for GID) is remembered separately
                new_shadow = Shadow(t, sh.cut)
                shadow["__rows__" + a[0]] = sh
        elif op == "GALL":
            pass
        elif op == "GID":
            new_shadow = shadow.get("__rows__" + a[1])
        elif op in AGGREGATES:
            new_shadow = shadow.get(a[1])
            if op == "GFIRST":
                mono[a[0]] = True
        elif op in ("FILL", "IOTA"):
            new_shadow = shadow.get(a[-1])
            if op == "IOTA":
                mono[a[0]] = True
        elif op in ELEMENTWISE:
            new_shadow = first_shadow(ir.sources(ins))
        # LOAD and anything else: no shadow

        for d in dsts:
            if new_shadow is not None:
                shadow[d] = new_shadow
            else:
                shadow.pop(d, None)
            if op not in ("SORT", "TOPK", "GATHER", "IDX", "SLICE", "GFIRST", "IOTA"):
                mono.pop(d, None)

    raise ir.ParseError("program has no OUT")
