import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from minivm import datagen  # noqa: E402
from minivm.schema import Schema  # noqa: E402

MINIVM = os.path.join(ROOT, "bin", "minivm")
SCHEMA = os.path.join(ROOT, "examples", "schema.json")


class DataGen(unittest.TestCase):
    def test_minivm_accepts_every_profile(self):
        """bin/minivm checks every declared constraint; it must accept our data."""
        s = Schema(SCHEMA)
        prog = Path(os.path.join(ROOT, "examples", "programs", "q0001.mini")).read_text()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.json")
            for prof in datagen.PROFILES:
                for seed in range(8):
                    with open(path, "w") as f:
                        json.dump(datagen.generate(s, seed, prof, prog), f)
                    r = subprocess.run([MINIVM, "--schema", path], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, f"{prof}/{seed}: {r.stderr}")

    def test_deterministic(self):
        s = Schema(SCHEMA)
        a = json.dumps(datagen.generate(s, 7, "nulls", "GT m, a, 100"))
        b = json.dumps(datagen.generate(s, 7, "nulls", "GT m, a, 100"))
        self.assertEqual(a, b)

    def test_profiles_hit_their_target(self):
        s = Schema(SCHEMA)
        empties = sum(len(t["rows"]) == 0
                      for seed in range(5)
                      for t in datagen.generate(s, seed, "empty").values())
        self.assertGreater(empties, 10)
        nulls = sum(v is None
                    for t in datagen.generate(s, 1, "nulls").values()
                    for r in t["rows"] for v in r)
        self.assertGreater(nulls, 20)

    def test_literals_extracted(self):
        lits = datagen.Literals("GT m, a, 750.00 ; 99\nEQ y, x, 2024\nIS z, s, 'it''s'\nLT d, e, #2024-01-31#")
        self.assertIn(2024, lits.ints)
        self.assertNotIn(99, lits.ints)            # inside a comment
        self.assertIn("it's", lits.strs)
        self.assertIn("2024-01-31", lits.dates)


if __name__ == "__main__":
    unittest.main()
