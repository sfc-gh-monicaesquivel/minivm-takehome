"""Per-instruction cycle profile of a MiniVM program.

    python3 scripts/profile.py program.mini [tables.json]

Runs the program's prefixes (instructions 1..k, ending with an OUT of a
column register that is set) and prints how many cycles each instruction adds.
Approximate where a prefix can't end in a valid OUT; used to decide which
rewrite rules are worth building.
"""
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from minivm import ir  # noqa: E402

GROUP_SET_OPS = {"GROUP", "GALL"}


def cycles(text, data):
    with tempfile.NamedTemporaryFile("w", suffix=".mini", delete=False) as f:
        f.write(text)
    r = subprocess.run([os.path.join(ROOT, "bin", "minivm"), f.name, data],
                       capture_output=True, text=True)
    os.unlink(f.name)
    return json.loads(r.stdout)["cycles"] if r.returncode == 0 else None


def main():
    prog_path = sys.argv[1]
    data = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "examples", "data.json")
    prog = ir.parse(Path(prog_path).read_text())
    total = cycles(ir.render(prog), data)
    rows, prev, last_col = [], 0, None
    for k, ins in enumerate(prog[:-1]):
        if ins.op not in GROUP_SET_OPS:
            last_col = ir.dests(ins)[0]
        c = cycles(ir.render(prog[:k + 1] + [ir.Instr("OUT", [last_col])]), data) if last_col else None
        cost = None if c is None else c - 4 - prev
        if c is not None:
            prev = c - 4
        rows.append((cost, k + 1, ins.render()))
    print(f"total {total} cycles")
    for cost, n, text in sorted(rows, key=lambda r: -(r[0] or 0))[:15]:
        share = f"{100 * cost / total:5.1f}%" if cost else "    ?"
        print(f"{cost if cost is not None else '?':>7} {share}  #{n:<4} {text[:70]}")


if __name__ == "__main__":
    main()
