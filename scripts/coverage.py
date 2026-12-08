"""Opcode coverage of the program corpus.

    python3 scripts/coverage.py [DIR_OR_FILE ...]

Lists, for every MiniVM opcode, how many corpus programs use it, and exits
non-zero if any opcode is never used (plan task B1). Defaults to
examples/programs and tests/programs.
"""
import os
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from minivm import ir, opcodes  # noqa: E402
from minivm.evaluator import program_files  # noqa: E402


def coverage(paths):
    use = {op: [] for op in sorted(opcodes.ALL)}
    for p in program_files(paths):
        for op in {i.op for i in ir.parse(Path(p).read_text())}:
            use.setdefault(op, []).append(os.path.basename(p)[:-5])
    return use


def main():
    paths = sys.argv[1:] or [os.path.join(ROOT, "examples", "programs"),
                             os.path.join(ROOT, "tests", "programs")]
    use = coverage(paths)
    missing = [op for op, progs in use.items() if not progs]
    for op, progs in use.items():
        print(f"{op:8} {len(progs):3}  {', '.join(sorted(progs)[:6])}{' ...' if len(progs) > 6 else ''}")
    print(f"{len(use) - len(missing)}/{len(use)} opcodes used"
          + (f"; never used: {', '.join(missing)}" if missing else ""))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
