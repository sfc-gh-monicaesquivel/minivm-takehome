"""Dependency model for MiniVM programs.

Registers can be overwritten (`SLICE r39, r39, 5`), so the model first puts
the program in SSA form: every definition gets a register name of its own and
every use is renamed to the definition that reaches it. After that, data
dependencies are just names:

  - defs[r]   index of the one instruction that sets r
  - users[r]  indexes of the instructions that read r
  - live      instructions reachable backwards from OUT; everything else is
              genuinely unused, because MiniVM programs are straight-line
              with no side effects other than the final OUT.

Removing an unused instruction can't change a successful result. It can only
remove an error (e.g. an unused DIV by zero), and when the original errors
anything goes.
"""
from typing import Dict, List, Set

from . import ir
from .ir import Instr


# ---- operand positions ----------------------------------------------------------

def source_slots(ins: Instr) -> List[int]:
    """Indexes into ins.args that hold a register read by the instruction
    (sort keys count: their first word is the register). Cached per instruction,
    keyed by its operands so a mutated instruction is recomputed."""
    key = (ins.op, tuple(ins.args))
    hit = ins.extra.get("slots")
    if hit is not None and hit[0] == key:
        return hit[1]
    op, a = ins.op, ins.args
    if op == "OUT":
        idx = range(len(a))
    elif op in ir.JOIN_OPS:
        idx = range(2, min(4, len(a)))
    elif op == "SORT":
        idx = range(1, len(a))
    elif op == "TOPK":
        idx = range(2, len(a))
    elif op == "LOAD":
        idx = []
    else:
        idx = range(1, len(a))
    slots = [k for k in idx if ir.is_register(_reg_of(a[k]))]
    ins.extra["slots"] = (key, slots)
    return slots


def dest_slots(ins: Instr) -> List[int]:
    if ins.op == "OUT":
        return []
    if ins.op in ir.JOIN_OPS:
        return [0, 1]
    return [0]


def _reg_of(tok: str) -> str:
    return tok.split(None, 1)[0] if " " in tok or "\t" in tok else tok


def _with_reg(tok: str, reg: str) -> str:
    parts = tok.split()
    return " ".join([reg] + parts[1:])


def sources(ins: Instr) -> List[str]:
    return [_reg_of(ins.args[k]) for k in source_slots(ins)]


def dests(ins: Instr) -> List[str]:
    return [ins.args[k] for k in dest_slots(ins)]


def rename_sources(ins: Instr, mapping: Dict[str, str]) -> Instr:
    args = list(ins.args)
    for k in source_slots(ins):
        r = _reg_of(args[k])
        if r in mapping:
            args[k] = _with_reg(args[k], mapping[r])
    return Instr(ins.op, args, ins.line, ins.comment)


# ---- SSA ----------------------------------------------------------------------------

def to_ssa(prog: List[Instr]) -> List[Instr]:
    """Give every definition its own register; rename uses accordingly.
    The first definition of a name keeps it, so most programs keep their names."""
    taken: Set[str] = set()
    for ins in prog:
        taken.update(dests(ins))
        taken.update(sources(ins))
    current: Dict[str, str] = {}
    seen: Set[str] = set()
    counter = [0]

    def fresh(base):
        while True:
            counter[0] += 1
            name = f"{base}_{counter[0]}"
            if name not in taken:
                taken.add(name)
                return name

    out = []
    for ins in prog:
        ins = rename_sources(ins, current)
        args = list(ins.args)
        ds = dest_slots(ins)
        # join with li == ri: one register holding the right positions
        same = ins.op in ir.JOIN_OPS and args[0] == args[1]
        for k in ds:
            r = args[k]
            if same and k == 1:
                args[1] = args[0]
                continue
            new = r if r not in seen else fresh(r)
            seen.add(r)
            current[r] = new
            args[k] = new
        out.append(Instr(ins.op, args, ins.line, ins.comment))
    return out


# ---- graph ----------------------------------------------------------------------

class Names:
    """Fresh register names, unique across a program and everything handed out."""

    def __init__(self, prog: List[Instr]):
        self.taken = {a.split()[0] for ins in prog for a in ins.args if a}
        self.k = 0

    def new(self, base: str) -> str:
        while f"{base}{self.k}" in self.taken:
            self.k += 1
        name = f"{base}{self.k}"
        self.taken.add(name)
        return name


class Graph:
    """Def/use graph of a program in SSA form."""

    def __init__(self, prog: List[Instr]):
        self.prog = prog
        self.defs: Dict[str, int] = {}
        self.users: Dict[str, List[int]] = {}
        for k, ins in enumerate(prog):
            for r in sources(ins):
                self.users.setdefault(r, []).append(k)
            for r in dests(ins):
                self.defs[r] = k

    def def_of(self, reg: str):
        k = self.defs.get(reg)
        return None if k is None else self.prog[k]

    def users_of(self, reg: str) -> List[int]:
        return self.users.get(reg, [])

    def live(self) -> Set[int]:
        """Instructions whose results reach OUT."""
        live: Set[int] = set()
        work = [k for k, ins in enumerate(self.prog) if ins.op == "OUT"]
        while work:
            k = work.pop()
            if k in live:
                continue
            live.add(k)
            for r in sources(self.prog[k]):
                d = self.defs.get(r)
                if d is not None and d not in live:
                    work.append(d)
        return live
