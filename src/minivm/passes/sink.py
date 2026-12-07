"""D4: sink element-wise work past gathers.

    s = F a, b, lit          (element-wise: row k of s depends only on row k of a, b)
    d = GATHER s, i
becomes
    a' = GATHER a, i
    b' = GATHER b, i
    d  = F a', b', lit

so F runs on |i| rows instead of |s| rows. This pays off when the gather keeps
few rows (after a filter, a join or a TOPK), which is where q0001 and q0007
spend half their cycles (string formatting on every row).

Correctness:
  - d[k] = F(a, b)[i[k]] = F(a[i[k]], b[i[k]]) because F is element-wise.
  - No new errors: F' only evaluates rows the original also evaluated (every
    i[k] is a row of s), so if F' fails on some row, so did the original F,
    and then anything goes. GATHER a, i is in range exactly when GATHER s, i
    was, since len(a) == len(s).
  - The original F is removed (by DCE) only when every user of s is a gather
    that gets sunk; otherwise sinking would add work, so it isn't done.

The rewrite is applied only when the estimated cycles go down (cost.py).
"""
from ..deps import Graph, Names
from ..ir import Instr, is_register
from ..opcodes import ELEMENTWISE
from .. import cost, sizes, types
from . import out_of_time

MAX_ROUNDS = 20


def _sink_once(prog, schema):
    g = Graph(prog)
    est = sizes.estimate(prog, schema)
    ty = types.infer(prog, schema)
    sb = cost.string_bytes(prog, schema, ty)
    names = Names(prog)
    rows = lambda r: est.get(r, sizes.DEFAULT_ROWS)

    for k, ins in enumerate(prog):
        if ins.op not in ELEMENTWISE:
            continue
        s = ins.args[0]
        users = g.users_of(s)
        if not users or any(prog[u].op != "GATHER" or prog[u].args[1] != s
                            or prog[u].args[2] == s for u in users):
            continue
        regs = [x for x in ins.args[1:] if is_register(x)]
        if not regs:
            continue
        before = cost.elementwise_cost(ins, rows(s), sb) + sum(cost.gather_cost(rows(prog[u].args[2])) for u in users)
        after = 0
        for u in users:
            n = rows(prog[u].args[2])
            after += cost.elementwise_cost(ins, n, sb) + len(set(regs)) * cost.gather_cost(n)
        if after >= before:
            continue

        replace = {}
        for u in users:
            d, _, i = prog[u].args
            mapping = {}
            new = []
            for r in dict.fromkeys(regs):
                r2 = names.new("__s")
                new.append(Instr("GATHER", [r2, r, i]))
                mapping[r] = r2
            args = [d] + [mapping.get(x, x) if is_register(x) else x for x in ins.args[1:]]
            new.append(Instr(ins.op, args, prog[u].line, prog[u].comment))
            replace[u] = new
        out = []
        for j, x in enumerate(prog):
            if j == k:
                continue                               # every user is rewritten
            out.extend(replace.get(j, [x]))
        return out, True
    return prog, False


def run(prog, schema=None):
    for _ in range(MAX_ROUNDS):
        if out_of_time():
            break
        prog, changed = _sink_once(prog, schema)
        if not changed:
            break
    return prog
