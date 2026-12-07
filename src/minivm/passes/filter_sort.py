"""D6: filter before sort.

    p  = SORT k1 d1, k2 d2, ...          (keys over the stored rows)
    x' = GATHER x, p                     (for the columns the predicate and output use)
    m  = F(x', ...)                      (element-wise predicate)
    i  = IDX m
    y  = GATHER x', i                    (for every column that's used after the filter)
becomes
    m0 = F(x, ...)                       (the same predicate on the unsorted rows)
    i0 = IDX m0
    kf = GATHER k, i0                    (each sort key, filtered)
    p2 = SORT kf d1, ...                 (sort only the kept rows)
    c  = GATHER i0, p2                   (their original positions, in sorted order)
    y  = GATHER x, c

Correctness: p[i] (the sorted positions that pass the filter, in sorted order)
equals i0[p2] (the passing positions, stably sorted by the keys): the sort is
stable in both, so ties keep their original relative order either way. The
predicate is element-wise and still evaluated on every row (only reordered), so
it can't create an error; the new SORT compares a subset of the rows the
original compared, so it can't either.

Applied only when, afterwards, the original SORT and every sorted column are
dead (all their users were rewritten), so the rewrite never adds a sort.
"""
from .. import ir
from ..deps import Graph, Names, sources
from ..facts import Facts
from ..ir import Instr
from ..opcodes import ELEMENTWISE


def _predicate_slice(m, g, p):
    """Element-wise instructions computing m from registers gathered by p.
    Returns (instruction indexes in program order, leaf registers) or None."""
    body, leaves, work, seen = set(), set(), [m], set()
    while work:
        r = work.pop()
        if r in seen:
            continue
        seen.add(r)
        k = g.defs.get(r)
        if k is None:
            return None
        ins = g.prog[k]
        if ins.op == "GATHER" and ins.args[2] == p:
            leaves.add(r)
        elif ins.op in ELEMENTWISE:
            body.add(k)
            work.extend(sources(ins))
        else:
            return None
    return sorted(body), leaves


def _rewrite_one(prog, g, names, facts):
    for k, ins in enumerate(prog):
        if ins.op != "IDX":
            continue
        i, m = ins.args
        # the predicate must come from columns gathered through one SORT
        mdef = g.def_of(m)
        if mdef is None:
            continue
        p = None
        for r in [m] + sources(mdef):
            d = g.def_of(r)
            while d is not None and d.op in ELEMENTWISE:
                d = g.def_of(sources(d)[0]) if sources(d) else None
            if d is not None and d.op == "GATHER":
                p = d.args[2]
                break
        if p is None or g.def_of(p) is None or g.def_of(p).op != "SORT":
            continue
        sl = _predicate_slice(m, g, p)
        if sl is None:
            continue
        body, leaves = sl
        # every use of i is `y = GATHER x', i` with x' = GATHER x, p (or x' = p)
        uses = g.users_of(i)
        if not uses or any(prog[u].op != "GATHER" or prog[u].args[2] != i for u in uses):
            continue
        gathered = {prog[u].args[1] for u in uses}
        ok = True
        for x1 in gathered:
            d = g.def_of(x1)
            if x1 != p and (d is None or d.op != "GATHER" or d.args[2] != p):
                ok = False
        # the sorted columns and p must have no other users, so the old sort dies
        allowed = set(body) | set(uses) | {k}
        sorted_cols = leaves | (gathered - {p})
        for x1 in sorted_cols:
            if any(u not in allowed for u in g.users_of(x1)):
                ok = False
        pdefs = {g.defs[x1] for x1 in sorted_cols}
        if any(u not in pdefs and u not in allowed for u in g.users_of(p)):
            ok = False
        if not ok:
            continue

        sort = g.def_of(p)
        base = lambda x1: g.def_of(x1).args[1]       # x for x' = GATHER x, p
        # every column must have the sort keys' length on ANY data, or the new
        # GATHER key, i0 could index out of range where the original didn't
        key0 = ir.sort_key(sort.args[1])[0]
        if not all(facts.same_space(base(x1), key0) for x1 in sorted_cols):
            continue
        new = []
        rename = {x1: base(x1) for x1 in leaves}
        for b in body:
            bi = prog[b]
            d0 = names.new("__f")
            rename[bi.args[0]] = d0
            args = [d0] + [rename.get(a, a) if ir.is_register(a) else a for a in bi.args[1:]]
            new.append(Instr(bi.op, args))
        m0 = rename[m] if m in rename else m
        i0 = names.new("__f")
        new.append(Instr("IDX", [i0, m0]))
        keys = []
        for key in sort.args[1:]:
            reg, direction, nulls = ir.sort_key(key)
            kf = names.new("__f")
            new.append(Instr("GATHER", [kf, reg, i0]))
            keys.append(f"{kf} {direction} {nulls}")
        p2, c = names.new("__f"), names.new("__f")
        new.append(Instr("SORT", [p2] + keys))
        new.append(Instr("GATHER", [c, i0, p2]))
        replaced = {}
        for u in uses:
            y, x1, _ = prog[u].args
            if x1 == p:
                replaced[u] = Instr("GATHER", [y, i0, p2], prog[u].line, prog[u].comment)
            else:
                replaced[u] = Instr("GATHER", [y, base(x1), c], prog[u].line, prog[u].comment)
        out = []
        for j, x in enumerate(prog):
            if j == k:
                out.extend(new)                       # the filter, now before the sort
                continue
            out.append(replaced.get(j, x))
        return out
    return None


def run(prog, schema=None):
    names = Names(prog)
    for _ in range(10):
        new = _rewrite_one(prog, Graph(prog), names, Facts(prog, schema))
        if new is None:
            break
        prog = new
    return prog
