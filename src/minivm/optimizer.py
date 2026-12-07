"""./optimize program.mini schema.json: print an equivalent, cheaper program.

The program is parsed, put in SSA form (deps.to_ssa), and run through a
pipeline of rewrite passes. Each pass maps a list of instructions to a new
list. After every pass the result is checked structurally (validate.py: one
final OUT with the same number of columns, nothing read before it is set);
a pass whose result fails the check, raises, or would exceed the time budget is
discarded and the pipeline continues with the previous program. If anything at
all goes wrong, the original program is printed unchanged, which is always
correct.

Passes are enabled by name; MINIVM_PASSES=dce,cse limits the pipeline to those
passes, which is how each rule is tested on its own with ./evaluate.
"""
import os
import sys
import time

from . import deps, ir
from .schema import Schema
from .validate import static_problems
from . import passes as _passes
from .passes import PIPELINE

BUDGET_S = 0.5          # headroom under the 1 s limit for start-up, output and slower machines


def optimize(text: str, schema=None, passes=None, deadline=None, log=None):
    prog = ir.parse(text)
    ncols = len(prog[-1].args) if prog and prog[-1].op == "OUT" else None
    if static_problems(prog, ncols):
        return text                     # original is invalid: anything goes; keep it
    cur = deps.to_ssa(prog)
    if static_problems(cur, ncols):
        return text
    _passes.DEADLINE[0] = deadline
    names = passes if passes is not None else [n for n, _ in PIPELINE]
    slowest = 0.0                       # longest pass + validation so far
    for _ in range(3):                  # a few rounds: one rule's output feeds another
        before = ir.render(cur)
        for name, fn in PIPELINE:
            if name not in names:
                continue
            start = time.monotonic()
            if deadline is not None and start + slowest > deadline:
                return ir.render(cur)   # the next pass might not finish in time
            try:
                new = fn(cur, schema)
            except Exception as e:      # a pass bug must never break the output
                if log:
                    log(f"pass {name} failed: {e!r}")
                continue
            problems = static_problems(new, ncols)
            slowest = max(slowest, time.monotonic() - start)
            if problems:
                if log:
                    log(f"pass {name} produced an invalid program: {problems}")
                continue
            cur = new
        if ir.render(cur) == before:
            break
    return ir.render(cur)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("usage: optimize program.mini schema.json", file=sys.stderr)
        return 2
    t0 = time.monotonic()
    with open(argv[0]) as f:
        text = f.read()
    try:
        schema = Schema(argv[1])
    except Exception:
        schema = None
    env = os.environ.get("MINIVM_PASSES")
    passes = None if env is None else [p for p in env.split(",") if p]
    log = (lambda m: print(m, file=sys.stderr)) if os.environ.get("MINIVM_DEBUG") else None
    try:
        out = optimize(text, schema, passes, deadline=t0 + BUDGET_S, log=log)
    except Exception as e:
        if log:
            log(f"optimizer failed, printing the original: {e!r}")
        out = text
    sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
