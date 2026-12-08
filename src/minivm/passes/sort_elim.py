"""Sort elimination: drop a SORT whose order the program never uses.

The task: "Order doesn't matter unless the input program specifies it." A
SORT specifies nothing when its order doesn't reach OUT (order.py tracks which
SORT/TOPK instructions determine the output order, including through a later
stable re-sort's ties). Such a sort can be replaced by IOTA (the identity
permutation) if nothing after it depends on the order for its VALUES.

Every register that depends on the sort is tracked as
  ("perm", o)        the same values as before, in another row order o
  ("pidx", t, o)     positions into rows in order t, listed in row order o
  ("one", o)         a GALL group set over rows in order o
  ("pset", o, og)    a GROUP set over rows in order o; its groups in order og
Only these steps are allowed; anything else keeps the sort:
  element-wise / FILL over operands in one order             -> ("perm", o)
  IOTA                                                       -> unchanged (0..n-1)
  GATHER plain, ("perm", o) positions                        -> ("perm", o)
  GATHER ("perm", t), ("pidx", t, o)                         -> ("perm", o)
  IDX ("perm", o)                                            -> ("pidx", o, o)
  HJOIN/NLJOIN with one key permuted (pairs follow the left rows)
  GALL / GROUP over keys in one order                        -> group set
  GSUM/GCOUNT/GCOUNTV/GMIN/GMAX: per GALL, one value, unchanged;
                                 per GROUP, ("perm", og)
  OUT of columns all in one order, only when the order analysis says this
      sort doesn't determine the output order (or of unchanged columns)
Not allowed: TOPK and SLICE (which rows are kept), GFIRST and GID (which row /
which number a group gets), SORT of permuted keys, both join keys permuted,
mixing row orders, and positions used as data.

GSUM is exact and doesn't depend on the order of the rows
(docs/instructions/grouping.md); GMIN/GMAX/GCOUNT/GCOUNTV are
order-independent. No new errors: IOTA can't fail, and every other
instruction sees the same values, only in another order.
"""
from .. import ir, order
from ..deps import sources
from ..ir import Instr
from ..opcodes import ELEMENTWISE

ORDER_FREE_AGGS = {"GSUM", "GCOUNT", "GCOUNTV", "GMIN", "GMAX"}


def _safe_to_drop(prog, k, order_sources):
    """Can SORT at index k become IOTA without changing any output value?"""
    p = prog[k].args[0]
    kind = {p: ("perm", "sorted")}
    for idx, ins in enumerate(prog[k + 1:], start=k + 1):
        op, a = ins.op, ins.args
        srcs = sources(ins)
        tainted = [r for r in srcs if r in kind]
        if op == "OUT" and not tainted:
            return True                                # nothing the sort touched is output
        if not tainted:
            continue
        ks = [kind[r] for r in tainted]
        orders = {x[1] for x in ks if x[0] == "perm"}
        one_perm_order = all(x[0] == "perm" for x in ks) and len(orders) == 1
        everything = len(tainted) == len(srcs)
        if op == "OUT":
            if not (everything and one_perm_order):
                return False
            return k not in order_sources
        if op in ELEMENTWISE or op == "FILL":
            if not (everything and one_perm_order):
                return False
            kind[a[0]] = ("perm", orders.pop())
        elif op == "IOTA":
            continue                                   # 0..n-1 whatever the order
        elif op == "GATHER":
            _, s, i = a
            src, ind = kind.get(s), kind.get(i)
            if src is None and ind is not None and ind[0] == "perm":
                kind[a[0]] = ("perm", ind[1])
            elif (src is not None and src[0] == "perm" and ind is not None
                  and ind[0] == "pidx" and ind[1] == src[1]):
                kind[a[0]] = ("perm", ind[2])
            else:
                return False
        elif op == "IDX":
            if not one_perm_order:
                return False
            o = orders.pop()
            kind[a[0]] = ("pidx", o, o)
        elif op in ir.JOIN_OPS:
            if a[0] == a[1]:
                return False
            lk, rk = kind.get(a[2]), kind.get(a[3])
            if (lk is None) == (rk is None):
                return False                           # both keys permuted (or neither)
            if lk is not None:
                if lk[0] != "perm":
                    return False
                o = lk[1]                              # pairs follow the left rows
                kind[a[0]], kind[a[1]] = ("pidx", o, o), ("perm", o)
            else:
                if rk[0] != "perm":
                    return False
                o = ("join", idx)                      # partners of each left row reordered
                kind[a[0]], kind[a[1]] = ("perm", o), ("pidx", rk[1], o)
        elif op in ("GALL", "GROUP"):
            if not (everything and one_perm_order):
                return False
            o = orders.pop()
            kind[a[0]] = ("one", o) if op == "GALL" else ("pset", o, ("groups", idx))
        elif op in ORDER_FREE_AGGS:
            g = kind.get(a[1])
            if g is None or g[0] not in ("one", "pset"):
                return False
            if len(a) > 2 and kind.get(a[2]) != ("perm", g[1]):
                return False
            if g[0] == "pset":
                kind[a[0]] = ("perm", g[2])
            # one group: a single value, the same whatever the order
        else:
            return False                               # TOPK, SLICE, SORT, GFIRST, GID, ...
    return False


def run(prog, schema=None):
    info = order.instrument(ir.render(prog))
    for k, ins in enumerate(prog):
        if ins.op == "SORT" and _safe_to_drop(prog, k, info.sources):
            out = list(prog)
            out[k] = Instr("IOTA", [ins.args[0], ir.sort_key(ins.args[1])[0]], ins.line, ins.comment)
            return out                                 # one per round; the driver repeats
    return prog
