"""Foreign-key lookup joins: facts from `refs` + `key` + `not_null`.

A join  L, R = HJOIN/NLJOIN lk, rk  is a *lookup* when, on ANY data with the
schema:
  - rk is a direct LOAD of a table's whole single-column `key` (no NULLs, no
    duplicates), and
  - lk's values come from a column that `refs` that key and is not_null
    (values kept by GATHER/SLICE, so lk may be a filtered subset).
Then every left row matches exactly one right row, so the pairs are the left
rows in order, one each. That gives three rewrites:

F1  L is 0..|lk|-1:  L = IOTA lk  (and GATHER x, L with x the length of lk is x,
    which the constraints pass then removes).
F2  GATHER k, rk, R  is  lk  itself (the matched key equals the left key), when
    both columns have the same type, so values print the same.
F3  c = GATHER R, f  (the right positions of some left rows)  becomes
        kf = GATHER lk, f ;  _, c = HJOIN kf, rk
    because each kf row also matches exactly one right row, in kf's order.
    Applied when R has no other use, so the big join disappears, and f is
    estimated smaller than lk.

Errors: the original join can't fail on these keys (same column type family,
non-NULL); GATHER lk, f checks f against |lk| = |R|, the same check
GATHER R, f made. No other new operation can fail.
"""
from .. import ir, sizes
from ..deps import Graph, Names, rename_sources
from ..facts import Facts
from ..ir import Instr


def _lookup(ins, g, f, schema):
    """(left table col type, right col type) if this join is a FK->PK lookup."""
    if schema is None or ins.op not in ir.JOIN_OPS or ins.args[0] == ins.args[1]:
        return None
    lk, rk = ins.args[2], ins.args[3]
    d = g.def_of(rk)
    if d is None or d.op != "LOAD":
        return None
    rt, rc = d.args[1].lower().split(".")
    try:
        rtab = schema[rt]
    except KeyError:
        return None
    if rtab.key != [rc]:
        return None
    ltab, lc = f.table(lk)
    if ltab is None or not f.not_null(lk):
        return None
    target = ltab.refs.get(lc)
    if target is None or target.lower() != f"{rt}.{rc}":
        return None
    return ltab.columns.get(lc), rtab.columns.get(rc)


def run(prog, schema=None):
    names = Names(prog)
    for _ in range(10):
        g = Graph(prog)
        f = Facts(prog, schema)
        est = sizes.estimate(prog, schema)
        changed = None
        for k, ins in enumerate(prog):
            types = _lookup(ins, g, f, schema)
            if types is None:
                continue
            L, R, lk, rk = ins.args[:4]
            # F2: GATHER k, rk, R  ->  k is lk
            alias = {}
            for u in g.users_of(R):
                ui = prog[u]
                if ui.op == "GATHER" and ui.args[1] == rk and ui.args[2] == R and types[0] == types[1]:
                    alias[ui.args[0]] = lk
            if alias:
                changed = [rename_sources(x, alias) for j, x in enumerate(prog)
                           if not (prog[j].op == "GATHER" and prog[j].args[0] in alias)]
                break
            # F1: L = IOTA lk
            if g.users_of(L):
                L2 = names.new("__q")
                new = list(prog)
                new.insert(k + 1, Instr("IOTA", [L2, lk]))
                changed = [rename_sources(x, {L: L2}) if j > k else x for j, x in enumerate(new)]
                break
            # F3: c = GATHER R, f  ->  join only the keys of those rows
            uses = g.users_of(R)
            if uses and all(prog[u].op == "GATHER" and prog[u].args[1] == R and prog[u].args[2] != R
                            for u in uses):
                small = all(est.get(prog[u].args[2], sizes.DEFAULT_ROWS) < est.get(lk, sizes.DEFAULT_ROWS)
                            for u in uses)
                if small:
                    out = list(prog)
                    for u in sorted(uses, reverse=True):
                        c, _, fi = prog[u].args
                        kf, junk = names.new("__q"), names.new("__q")
                        out[u:u + 1] = [Instr("GATHER", [kf, lk, fi]),
                                        Instr(ins.op, [junk, c, kf, rk] + ins.args[4:],
                                              prog[u].line, prog[u].comment)]
                    changed = out
                    break
        if changed is None:
            return prog
        prog = changed
    return prog
