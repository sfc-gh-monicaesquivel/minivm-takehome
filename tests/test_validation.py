"""Validation tests named in docs/PLAN.md: G2, A4, B1 and D10.

G2   the optimized example programs give exactly the provided expected results
A4   the optimizer's opcode table matches the opcode index in the docs
B1   every opcode is used by at least one corpus program
D10  the cost formulas the rules decide with match bin/minivm's cycles exactly
     (given the true row counts and string bytes; the row-count *estimates*
     come from stats and are only used to choose between correct rewrites)
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from minivm import cost, ir, opcodes  # noqa: E402
from minivm.passes import join_choice  # noqa: E402

MINIVM = os.path.join(ROOT, "bin", "minivm")
OPTIMIZE = os.path.join(ROOT, "optimize")
SCHEMA = os.path.join(ROOT, "examples", "schema.json")
DATA = os.path.join(ROOT, "examples", "data.json")


def minivm(text, tables):
    with tempfile.TemporaryDirectory() as d:
        p, t = os.path.join(d, "p.mini"), os.path.join(d, "t.json")
        Path(p).write_text(text)
        Path(t).write_text(tables if isinstance(tables, str) else json.dumps(tables))
        r = subprocess.run([MINIVM, p, t], capture_output=True, text=True)
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout)


class ExpectedResults(unittest.TestCase):
    """G2: optimized output == examples/expected/*.json, row for row."""

    def test_optimized_examples_match_expected_files(self):
        data = Path(DATA).read_text()
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            prog = os.path.join(ROOT, "examples", "programs", name)
            exp = json.loads(Path(ROOT, "examples", "expected", name[:-5] + ".json").read_text())
            r = subprocess.run([OPTIMIZE, prog, SCHEMA], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            got = minivm(r.stdout, data)
            self.assertEqual(got["ncols"], exp["ncols"], name)
            self.assertEqual(got["rows"], exp["rows"], name)
            self.assertLessEqual(got["cycles"], exp["cycles"], name)


class OpcodeTable(unittest.TestCase):
    """A4: opcodes.ALL is exactly the opcode index in docs/instructions/README.md."""

    def test_matches_docs_index(self):
        text = Path(ROOT, "docs", "instructions", "README.md").read_text()
        index = text[text.index("## Index"):]
        documented = set(re.findall(r"^\| \[`([A-Z]+)`\]", index, re.M))
        self.assertEqual(len(documented), 57)
        self.assertEqual(opcodes.ALL, documented)

    def test_every_elementwise_opcode_has_a_cost(self):
        for op in opcodes.ELEMENTWISE:
            self.assertIn(opcodes.ELEMENTWISE[op], (1, 2, 6), op)


class Coverage(unittest.TestCase):
    """B1: every opcode appears in at least one corpus program."""

    def test_all_opcodes_used(self):
        import coverage as cov
        use = cov.coverage([os.path.join(ROOT, "examples", "programs"),
                            os.path.join(ROOT, "tests", "programs")])
        missing = [op for op, progs in use.items() if not progs]
        self.assertEqual(missing, [])

    def test_corpus_size(self):
        n = len([f for d in ("examples/programs", "tests/programs")
                 for f in os.listdir(os.path.join(ROOT, d)) if f.endswith(".mini")])
        self.assertGreaterEqual(n, 20)


class CostModel(unittest.TestCase):
    """D10: the formulas in cost.py and join_choice.py reproduce bin/minivm's cycles."""

    N = 7
    # fixed-length strings and no NULLs, so string bytes are exact per row
    T = {"t": {"columns": [{"name": "s", "type": "STR"}, {"name": "w", "type": "STR"},
                           {"name": "a", "type": "INT"}, {"name": "b", "type": "INT"},
                           {"name": "x", "type": "NUM"}, {"name": "d", "type": "DATE"}],
               "rows": [[f"ab{i}", f"wxyz{i}", i + 1, 2 * i + 1, f"{i}.25", f"2024-01-0{i + 1}"]
                        for i in range(7)]}}
    BYTES = {"s": 3, "w": 5, "a": 0, "b": 0, "x": 0, "d": 0}

    def op_cycles(self, line, loads):
        """Cycles of one instruction: total minus its LOADs (4 + n each) and OUT (4)."""
        text = "".join(f"LOAD {r}, t.{r}\n" for r in loads) + line + "\nOUT z\n"
        total = minivm(text, self.T)["cycles"]
        return total - len(loads) * (4 + self.N) - 4

    def test_elementwise_costs(self):
        cases = [  # (instruction, registers it reads, string bytes of its result)
            ("ADD z, a, b", "ab", 0), ("MUL z, a, x", "ax", 0), ("DIV z, x, a", "xa", 0),
            ("IDIV z, b, a", "ab", 0), ("MOD z, b, a", "ab", 0), ("NEG z, a", "a", 0),
            ("EQ z, s, w", "sw", 0), ("LT z, s, 'abc'", "s", 0), ("GT z, a, 3", "a", 0),
            ("NE z, w, 'q'", "w", 0), ("IS z, s, s", "s", 0),
            ("UPPER z, s", "s", 3), ("RTRIM z, w", "w", 5), ("CAT z, s, w", "sw", 8),
            ("CAT z, s, '--'", "s", 5), ("LEFT z, w, 2", "w", 2), ("LEN z, w", "w", 0),
            ("NVL z, s, 'x'", "s", 3), ("ISNULL z, s", "s", 0),
            ("YEAR z, d", "d", 0), ("DATEADD z, d, 3", "d", 0), ("TRUNC z, x", "x", 0),
        ]
        for line, regs, result_bytes in cases:
            ins = ir.parse(line)[0]
            sb = {r: self.BYTES[r] for r in regs}
            sb["z"] = result_bytes
            want = cost.elementwise_cost(ins, self.N, sb)
            got = self.op_cycles(line, list(dict.fromkeys(regs)))
            self.assertEqual(want, got, line)

    def test_gather_cost(self):
        got = self.op_cycles("IOTA i, a\nGATHER z, a, i", ["a"]) - (4 + self.N)
        self.assertEqual(cost.gather_cost(self.N), got)

    def test_join_costs(self):
        for keys, nbytes in (("a, b", 0), ("s, s", 3)):
            for op in ("NLJOIN", "HJOIN"):
                regs = sorted(set(keys.replace(" ", "").split(",")))
                text = "".join(f"LOAD {r}, t.{r}\n" for r in regs) + f"{op} z, r, {keys}\nOUT z\n"
                res = minivm(text, self.T)
                pairs = len(res["rows"])
                got = res["cycles"] - len(regs) * (4 + self.N) - 4
                nl, hj = join_choice._costs(self.N, self.N, nbytes, nbytes)
                want = 4 + (nl if op == "NLJOIN" else hj) + 2 * pairs
                self.assertEqual(want, got, f"{op} on {keys}")


if __name__ == "__main__":
    unittest.main()
