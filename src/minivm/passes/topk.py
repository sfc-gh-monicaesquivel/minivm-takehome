"""D9: take the first n rows as early as possible, and use TOPK for a sort's first n.

R0  GATHER d, x, i  with  i = SLICE (IOTA s), n  and x the same length as s
        ->  d = SLICE x, n
    (positions 0..n-1 of x are its first n values).
R1  y = SLICE s, n  with  s = GATHER x, i  (s used only by such SLICEs)
        ->  i2 = SLICE i, n ;  y = GATHER x, i2
    GATHER(x, i)[:n] == x[i[:n]]. The new GATHER checks only the first n
    indexes, a subset of what the original checked, so it can only lose errors.
    Never more expensive: the gather now produces min(n, |i|) values.
R2  i2 = SLICE p, n  with  p = SORT keys  (every user of p is SLICE p, n)
        ->  i2 = TOPK n, keys
    docs/instructions/sorting.md: TOPK gives "the first n positions of the
    order SORT would produce for the same keys". Same values, same order, ties
    included. Applied only when TOPK's worst case can't cost more than
    SORT's best case (see _topk_never_slower): TOPK's cost depends on the
    input order, which the stats can't predict, so the rule is conservative.
    That's a cost decision, never a correctness one.
"""
from .. import ir, sizes, types
from ..deps import Graph, Names, rename_sources
from ..facts import Facts
from ..ir import Instr


def _topk_never_slower(n, rows, nkeys):
    """Worst-case TOPK cycles <= best-case SORT cycles (docs/cycles.md).

    TOPK: each row is compared with the current n-th, then placed by binary
    search (<= 1 + ceil(log2(n+1)) comparisons) and up to n rows are shifted.
    SORT: a top-down merge sort makes at least (rows/2)*floor(log2 rows)
    comparisons. A comparison costs between 2 (first key differs) and 2*nkeys
    (all keys examined) for non-string keys. The worst case for TOPK is input
    that keeps replacing the top n (measured: 31 payments, n = 4: SORT 489,
    TOPK 537), so the typical big wins (8,000 rows, n = 4: 220k -> 48k) only
    count when even the worst case can't lose."""
    if rows < 2:
        return False
    import math
    topk_worst = rows * (1 + math.ceil(math.log2(n + 1))) * 2 * nkeys + rows * n
    sort_best = (rows // 2) * math.floor(math.log2(rows)) * 2
    return topk_worst <= sort_best


def run(prog, schema=None):
    names = Names(prog)
    for _ in range(20):
        g = Graph(prog)
        f = Facts(prog, schema)
        est = sizes.estimate(prog, schema)
        changed = None
        for k, ins in enumerate(prog):
            op, a = ins.op, ins.args
            # R0
            if op == "GATHER":
                i = g.def_of(a[2])
                if i is not None and i.op == "SLICE":
                    io = g.def_of(i.args[1])
                    if io is not None and io.op == "IOTA" and f.same_space(a[1], io.args[1]):
                        changed = (k, [Instr("SLICE", [a[0], a[1], i.args[2]], ins.line, ins.comment)])
                        break
            # R1
            if op == "SLICE":
                s = g.def_of(a[1])
                if s is not None and s.op == "GATHER" and s.args[2] != a[1] and \
                        all(prog[u].op == "SLICE" for u in g.users_of(a[1])):
                    i2 = names.new("__k")
                    changed = (k, [Instr("SLICE", [i2, s.args[2], a[2]]),
                                   Instr("GATHER", [a[0], s.args[1], i2], ins.line, ins.comment)])
                    break
                # R2
                p = s
                if p is not None and p.op == "SORT":
                    users = g.users_of(a[1])
                    if all(prog[u].op == "SLICE" and prog[u].args[2] == a[2] for u in users):
                        n = int(a[2])
                        keys = [ir.sort_key(x)[0] for x in p.args[1:]]
                        key0 = keys[0]
                        known = f.table(key0)[0] is not None      # sizes from real stats only
                        strings = any(types.infer(prog, schema).get(x) in (None, "STR") for x in keys)
                        rows = est.get(key0, sizes.DEFAULT_ROWS)
                        if known and not strings and _topk_never_slower(n, rows, len(keys)):
                            changed = (k, [Instr("TOPK", [a[0], a[2]] + p.args[1:], ins.line, ins.comment)])
                            break
        if changed is None:
            return prog
        k, new = changed
        prog = prog[:k] + new + prog[k + 1:]
    return prog
