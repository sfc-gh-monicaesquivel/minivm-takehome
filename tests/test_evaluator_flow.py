"""Tier order and early stop of ./evaluate."""
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from minivm import evaluator  # noqa: E402

EVALUATE = os.path.join(ROOT, "evaluate")


def evaluate_with(script_body, *extra):
    """Run ./evaluate on a throw-away optimizer; return (exit code, stderr, seconds)."""
    with tempfile.TemporaryDirectory() as d:
        opt = os.path.join(d, "opt")
        with open(opt, "w") as f:
            f.write("#!/bin/sh\n" + script_body + "\n")
        os.chmod(opt, 0o755)
        t0 = time.monotonic()
        r = subprocess.run([EVALUATE, opt, *extra], capture_output=True, text=True)
        return r.returncode, r.stderr, time.monotonic() - t0


class StaticProblems(unittest.TestCase):
    def test_valid_program(self):
        self.assertEqual(evaluator.static_problems("LOAD a, t.c\nOUT a\n", 1), [])

    def test_problems(self):
        p = evaluator.static_problems
        self.assertTrue(p("LOAD a, t.c\n", 1))                       # no OUT
        self.assertTrue(p("LOAD a, t.c\nOUT a\nOUT a\n", 1))         # two OUTs
        self.assertTrue(p("LOAD a, t.c\nOUT a\n", 2))                # wrong ncols
        self.assertTrue(p("LOAD a, t.c\nOUT a, b\n", 2))             # undefined b
        self.assertTrue(p("EQ m, a, 'x\nOUT m\n", 1))                # unterminated string
        self.assertTrue(p("", 1))


class TierOrder(unittest.TestCase):
    def test_tiers_are_cheapest_first(self):
        self.assertEqual(evaluator.DATA_TIERS[0], "real")
        self.assertEqual(evaluator.DATA_TIERS[1:3], ["empty", "single"])
        self.assertEqual(evaluator.DATA_TIERS[-1], "wide")

    def test_static_defect_stops_before_data(self):
        # drop the last OUT column: caught statically, no data tier runs
        body = 'sed -E \'$ s/, *[A-Za-z_0-9]+ *$//\' "$1"'
        code, err, _ = evaluate_with(body)
        self.assertEqual(code, 1, err)
        self.assertIn("[tier static]", err)
        self.assertIn("tiers run: optimizer > static\n", err)

    def test_hang_is_reported_quickly(self):
        code, err, secs = evaluate_with("sleep 60; cat \"$1\"")
        self.assertEqual(code, 1, err)
        self.assertIn("[tier optimizer]", err)
        self.assertLess(secs, 6, "a hanging optimizer must be killed, not waited for")

    def test_keep_going_runs_every_tier(self):
        code, err, _ = evaluate_with('sed -E \'$ s/, *[A-Za-z_0-9]+ *$//\' "$1"',
                                     "--keep-going", "--seeds", "1")
        self.assertEqual(code, 1, err)
        self.assertIn("data:wide", err)


if __name__ == "__main__":
    unittest.main()
