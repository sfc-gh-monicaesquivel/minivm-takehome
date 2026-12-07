"""D3: gather folding.

    s = GATHER x, i
    d = GATHER s, j          d[k] = s[j[k]] = x[i[j[k]]]
becomes
    c = GATHER i, j          (one composed index, shared by every column)
    d = GATHER x, c

Correctness: GATHER(i, j) checks j against len(i) = len(s), the same check the
original's second GATHER makes, so it fails exactly when that one does. The
values of c are values of i, which the original already used to index x, so
GATHER x, c can't fail when the original succeeds. When the original fails
anything goes.

Cost: per column, the original pays for s (4 + |i|) and d (4 + |j|). After
folding, every s that has no other users is removed by DCE, and c (4 + |j|) is
paid once per (i, j) pair. The rewrite is applied to a pair's columns only when
the estimated saving is positive (sizes.py).
"""
from collections import defaultdict

from ..deps import Graph, Names
from ..ir import Instr
from .. import sizes


def run(prog, schema=None):
    g = Graph(prog)
    est = sizes.estimate(prog, schema)
    names = Names(prog)
    groups = defaultdict(list)                 # (i, j) -> indexes of `d = GATHER s, j`
    for k, ins in enumerate(prog):
        if ins.op != "GATHER":
            continue
        _, s, j = ins.args
        inner = g.def_of(s)
        if inner is not None and inner.op == "GATHER":
            groups[(inner.args[2], j)].append(k)

    existing = {(ins.args[1], ins.args[2]): ins.args[0] for ins in prog if ins.op == "GATHER"}
    rewrite = {}                               # instruction index -> new instruction
    insert_before = {}                         # instruction index -> composed-index instruction
    for (i, j), ks in groups.items():
        folded = set(ks)
        saving = 0
        for s in {prog[k].args[1] for k in ks}:
            if all(u in folded for u in g.users_of(s)):
                saving += 4 + est.get(i, sizes.DEFAULT_ROWS)
        c = existing.get((i, j))
        cost = 0 if c else 4 + est.get(j, sizes.DEFAULT_ROWS)
        if saving <= cost:
            continue
        first = min(ks)
        if c is None or g.defs[c] > first:
            c = names.new("__c")
            existing[(i, j)] = c
            insert_before[first] = Instr("GATHER", [c, i, j])
        for k in ks:
            d, s, _ = prog[k].args
            x = g.def_of(s).args[1]
            rewrite[k] = Instr("GATHER", [d, x, c], prog[k].line, prog[k].comment)

    if not rewrite:
        return prog
    out = []
    for k, ins in enumerate(prog):
        if k in insert_before:
            out.append(insert_before[k])
        out.append(rewrite.get(k, ins))
    return out
