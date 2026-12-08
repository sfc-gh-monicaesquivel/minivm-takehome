"""D8: choose the cheaper join algorithm (NLJOIN <-> HJOIN).

docs/instructions/joins.md: "HJOIN gives the same result as NLJOIN, errors
included; only the cost differs." So swapping the opcode can't change any
result or error, and the choice is purely a cost decision (docs/cycles.md):

  NLJOIN  per pair of rows: 1 + bytes of the shorter string key  -> ~ |L|*|R|*(1 + b)
  HJOIN   per row of either side: 6 + its key's string bytes     -> ~ (|L|+|R|)*(6 + b)
  both    + 2 per output pair (the same for either)

Sizes come from the schema's stats (sizes.py), which describe the data the
program will run on. A join is switched only if the estimate says the other
algorithm saves at least MARGIN of the join's cost, because the estimates
are rough. NLJOIN is cheaper for very small tables (e.g. 86 lines x 4
categories), HJOIN for larger ones, so both directions are considered.

One caveat from docs/running.md: HJOIN uses the work limit up faster than its
cycles suggest. Switching to HJOIN is only done when it is estimated to be
cheaper, and on such joins NLJOIN's per-pair work is larger still, so the
work limit isn't brought closer in practice.
"""
from .. import cost, ir, sizes, types
from ..ir import Instr

MARGIN = 0.2


def _costs(n_left, n_right, bytes_left, bytes_right):
    shorter = min(bytes_left, bytes_right)
    nl = n_left * n_right * (1 + shorter)
    hj = n_left * (6 + bytes_left) + n_right * (6 + bytes_right)
    return nl, hj


def run(prog, schema=None):
    est = sizes.estimate(prog, schema)
    ty = types.infer(prog, schema)
    sb = cost.string_bytes(prog, schema, ty)
    out = []
    for ins in prog:
        if ins.op in ir.JOIN_OPS:
            lk, rk = ins.args[2], ins.args[3]
            nl, hj = _costs(est.get(lk, sizes.DEFAULT_ROWS), est.get(rk, sizes.DEFAULT_ROWS),
                            sb.get(lk, 0), sb.get(rk, 0))
            current, other = (nl, hj) if ins.op == "NLJOIN" else (hj, nl)
            if other < current * (1 - MARGIN):
                op = "HJOIN" if ins.op == "NLJOIN" else "NLJOIN"
                ins = Instr(op, list(ins.args), ins.line, ins.comment)
        out.append(ins)
    return out
