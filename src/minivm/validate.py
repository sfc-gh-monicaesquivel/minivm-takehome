"""Structural checks shared by the optimizer and the evaluator."""
from typing import List, Optional

from . import ir
from .deps import dests, sources


def static_problems(text_or_prog, ncols: Optional[int] = None) -> List[str]:
    """Problems visible without running the program (empty list if none):
    it must parse, end with its only OUT, have `ncols` OUT columns (if given),
    and never read a register before setting it."""
    if isinstance(text_or_prog, str):
        try:
            prog = ir.parse(text_or_prog)
        except ir.ParseError as e:
            return [f"does not parse: {e}"]
    else:
        prog = text_or_prog
    if not prog:
        return ["no instructions"]
    problems = []
    outs = [k for k, i in enumerate(prog) if i.op == "OUT"]
    if outs != [len(prog) - 1]:
        problems.append("must end with its only OUT")
    elif ncols is not None and len(prog[-1].args) != ncols:
        problems.append(f"OUT has {len(prog[-1].args)} columns, the original has {ncols}")
    defined = set()
    for ins in prog:
        for r in sources(ins):
            if r not in defined:
                problems.append(f"line {ins.line}: {ins.op} reads {r} before it is set")
                break
        defined.update(dests(ins))
        if len(problems) > 2:
            break
    return problems
