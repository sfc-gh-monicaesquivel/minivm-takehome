"""Self-join aggregate -> group aggregate (rewrite 1 of requirement #7).

The SQL idiom "each row with an aggregate over its group" written as a
self-join, as in q0006:

    L, R = HJOIN k, k [, NULLEQ]      every pair (i, j) with k[i] = k[j]
    v    = GATHER x, R                the partner row's value
    g    = GROUP L                    one group per left row
    a    = AGG g, v                   GMAX / GMIN / GSUM / GCOUNTV (or GCOUNT g)
    f    = GFIRST g
    pos  = GATHER L, f                which left row each group is

becomes, with keep = the rows whose key can match (non-NULL; all rows with NULLEQ),

    keep = IDX (NOT ISNULL k)         or IOTA k with NULLEQ
    kk   = GATHER k, keep
    xx   = GATHER x, keep
    g2   = GROUP kk
    a2   = AGG g2, xx                 one value per key
    a    = GATHER a2, (GID g2)        back to one value per kept row
    pos  = keep

Correctness (on any data):
  - Pairs are ordered by left position i, so the groups of `GROUP L` are the
    left rows that have at least one partner, in increasing order. Every row
    with a non-NULL key partners at least with itself; a NULL key matches
    nothing unless NULLEQ. So the groups are exactly `keep`, in order, and
    `pos = keep`.
  - For left row i, the partners' values {x[j] : k[j] = k[i]} are exactly the
    values of x in i's group of `GROUP kk`: HJOIN and GROUP compare keys the
    same way (docs/values.md Ordering: INT/NUM by value, strings by bytes),
    and with NULLEQ, NULL matches NULL just as GROUP puts NULLs together.
    GMAX/GMIN/GSUM/GCOUNTV/GCOUNT depend only on that multiset, and GSUM is
    exact and order-independent (docs/instructions/grouping.md).
  - Errors: HJOIN fails when two non-NULL keys can't be compared; GROUP fails
    in exactly that case too, on the same non-NULL keys. No other new
    operation can fail.

Cost: with n kept rows and P >= n pairs, the original pays about
24*n + 12*P cycles (join, gathers and grouping over every pair) and the rewrite
about 15*n (+ key bytes), so it is cheaper on any data.

Applied only when L, R, g and f have no users other than the ones above, so
the self-join and its pair-sized columns all become dead.
"""
from ..deps import Graph, Names, rename_sources
from ..facts import Facts
from ..ir import Instr

AGGS = {"GMAX", "GMIN", "GSUM", "GCOUNTV", "GCOUNT"}


def _match(prog, g, facts, k):
    """Return the rewrite plan for the self-join at index k, or None."""
    ins = prog[k]
    if ins.op not in ("HJOIN", "NLJOIN"):
        return None
    a = ins.args
    L, R, lk, rk = a[0], a[1], a[2], a[3]
    nulleq = len(a) > 4 and a[4].upper() == "NULLEQ"
    if L == R or lk != rk:
        return None
    key = lk
    # R: only `v = GATHER x, R` with x the same length as the key
    partners = []
    for u in g.users_of(R):
        ui = prog[u]
        if ui.op != "GATHER" or ui.args[2] != R or ui.args[1] == R:
            return None
        if not facts.same_space(ui.args[1], key):
            return None
        partners.append(u)
    # L: only `g = GROUP L` (single key) and `pos = GATHER L, f`
    groups, posg = [], []
    for u in g.users_of(L):
        ui = prog[u]
        if ui.op == "GROUP" and ui.args[1:] == [L]:
            groups.append(u)
        elif ui.op == "GATHER" and ui.args[1] == L and ui.args[2] != L:
            posg.append(u)
        else:
            return None
    if len(groups) != 1:
        return None
    gk = groups[0]
    gset = prog[gk].args[0]
    vregs = {prog[u].args[0]: prog[u].args[1] for u in partners}
    aggs, firsts = [], []
    for u in g.users_of(gset):
        ui = prog[u]
        if ui.op == "GCOUNT" and len(ui.args) == 2:
            aggs.append(u)
        elif ui.op in AGGS - {"GCOUNT"} and len(ui.args) == 3 and ui.args[2] in vregs:
            aggs.append(u)
        elif ui.op == "GFIRST":
            firsts.append(u)
        else:
            return None
    fregs = {prog[u].args[0] for u in firsts}
    for u in posg:
        if prog[u].args[2] not in fregs:
            return None
    for f in fregs:
        if any(prog[u].op != "GATHER" or prog[u].args[1] != L or prog[u].args[2] != f
               for u in g.users_of(f)):
            return None
    # the partner columns may only feed the aggregates
    for v in vregs:
        if any(u not in aggs for u in g.users_of(v)):
            return None
    if not aggs:
        return None
    return dict(join=k, key=key, nulleq=nulleq, partners=partners, group=gk,
                aggs=aggs, firsts=firsts, posg=posg, vregs=vregs)


def run(prog, schema=None):
    names = Names(prog)
    for _ in range(10):
        g = Graph(prog)
        facts = Facts(prog, schema)
        plan = None
        for k in range(len(prog)):
            plan = _match(prog, g, facts, k)
            if plan:
                break
        if plan is None:
            return prog

        key = plan["key"]
        new = []
        keep = names.new("__j")
        if plan["nulleq"]:
            new.append(Instr("IOTA", [keep, key]))
        else:
            isn, notn = names.new("__j"), names.new("__j")
            new += [Instr("ISNULL", [isn, key]), Instr("NOT", [notn, isn]), Instr("IDX", [keep, notn])]
        kk, g2, gid = names.new("__j"), names.new("__j"), names.new("__j")
        new += [Instr("GATHER", [kk, key, keep]), Instr("GROUP", [g2, kk]), Instr("GID", [gid, g2])]
        kept = {}                                   # x -> x gathered at keep
        for x in dict.fromkeys(plan["vregs"].values()):
            xx = names.new("__j")
            new.append(Instr("GATHER", [xx, x, keep]))
            kept[x] = xx
        for u in plan["aggs"]:
            ai = prog[u]
            a2 = names.new("__j")
            if ai.op == "GCOUNT":
                new.append(Instr("GCOUNT", [a2, g2]))
            else:
                new.append(Instr(ai.op, [a2, g2, kept[plan["vregs"][ai.args[2]]]]))
            new.append(Instr("GATHER", [ai.args[0], a2, gid], ai.line, ai.comment))
        drop = {plan["join"], plan["group"], *plan["partners"], *plan["aggs"],
                *plan["firsts"], *plan["posg"]}
        pos = {prog[u].args[0]: keep for u in plan["posg"]}      # pos = keep
        out = []
        for j, ins in enumerate(prog):
            if j == plan["join"]:
                out.extend(new)
            if j not in drop:
                out.append(rename_sources(ins, pos))
        prog = out
    return prog
