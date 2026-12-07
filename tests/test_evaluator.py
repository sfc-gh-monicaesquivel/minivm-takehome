import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from minivm import compare, ir, order  # noqa: E402

MINIVM = os.path.join(ROOT, "bin", "minivm")


def run(text, tables):
    with tempfile.TemporaryDirectory() as d:
        p, t = os.path.join(d, "p.mini"), os.path.join(d, "t.json")
        Path(p).write_text(text)
        Path(t).write_text(json.dumps(tables))
        r = subprocess.run([MINIVM, p, t], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)


T = {"t": {"columns": [{"name": "k", "type": "INT"}, {"name": "v", "type": "STR"}],
           "rows": [[2, "a"], [1, "b"], [2, "c"], [None, "d"], [1, "e"]]}}


def check(orig_text, opt_text, tables=T):
    info = order.instrument(orig_text)
    orig = run(info.program, tables)
    ranks = [r[info.ncols] for r in orig["rows"]] if info.ordered else None
    opt = run(opt_text, tables)
    return compare.compare(orig, opt, info.ordered, info.cut, info.ncols, ranks)


class ValueRules(unittest.TestCase):
    def test_numeric_tolerance(self):
        self.assertTrue(compare.values_equal("250.00", 250))
        self.assertTrue(compare.values_equal("1.0", "1.00"))
        self.assertTrue(compare.values_equal("1000000", "1000000.5"))      # 5e-7 relative
        self.assertFalse(compare.values_equal("1000000", "1000002"))       # 2e-6 relative
        self.assertTrue(compare.values_equal("170141183460469231731687303715884105727",
                                             "170141183460469231731687303715884105727"))

    def test_null_and_bool(self):
        self.assertFalse(compare.values_equal(None, 0))
        self.assertFalse(compare.values_equal(None, ""))
        self.assertTrue(compare.values_equal(None, None))
        self.assertFalse(compare.values_equal(True, 1))
        self.assertFalse(compare.values_equal(False, 0))

    def test_strings_exact(self):
        self.assertFalse(compare.values_equal("ab", "ab "))
        self.assertFalse(compare.values_equal("ab", "AB"))
        self.assertFalse(compare.values_equal("2024-01-01", "2024-01-02"))

    def test_multiset(self):
        self.assertIsNone(compare.multiset_diff([[1], [2], [2]], [[2], [1], [2]]))
        self.assertIsNotNone(compare.multiset_diff([[1], [2], [2]], [[1], [1], [2]]))
        self.assertIsNotNone(compare.multiset_diff([[1]], [[1], [1]]))


class OrderRules(unittest.TestCase):
    SORTED = ("LOAD k, t.k\nLOAD v, t.v\nSORT p, k ASC NF\n"
              "GATHER a, k, p\nGATHER b, v, p\nOUT a, b\n")

    def test_unsorted_program_ignores_order(self):
        orig = "LOAD k, t.k\nLOAD v, t.v\nOUT k, v\n"
        opt = ("LOAD k, t.k\nLOAD v, t.v\nSORT p, v DESC NF\n"
               "GATHER a, k, p\nGATHER b, v, p\nOUT a, b\n")
        self.assertIsNone(check(orig, opt))

    def test_sorted_program_requires_order(self):
        opt = "LOAD k, t.k\nLOAD v, t.v\nOUT k, v\n"
        self.assertIsNotNone(check(self.SORTED, opt))

    def test_ties_may_permute(self):
        # same key order, ties (k=1: b,e and k=2: a,c) reversed
        opt = ("LOAD k, t.k\nLOAD v, t.v\nSORT p, k ASC NF, v DESC NF\n"
               "GATHER a, k, p\nGATHER b, v, p\nOUT a, b\n")
        self.assertIsNone(check(self.SORTED, opt))

    def test_wrong_null_placement(self):
        opt = ("LOAD k, t.k\nLOAD v, t.v\nSORT p, k ASC NL\n"
               "GATHER a, k, p\nGATHER b, v, p\nOUT a, b\n")
        self.assertIsNotNone(check(self.SORTED, opt))

    def test_filter_after_sort_keeps_order(self):
        orig = self.SORTED.replace("OUT a, b", "NE m, b, 'c'\nIDX i, m\nGATHER x, a, i\nGATHER y, b, i\nOUT x, y")
        good = ("LOAD k, t.k\nLOAD v, t.v\nNE m, v, 'c'\nIDX i, m\nGATHER k2, k, i\nGATHER v2, v, i\n"
                "SORT p, k2 ASC NF\nGATHER a, k2, p\nGATHER b, v2, p\nOUT a, b\n")
        self.assertIsNone(check(orig, good))
        bad = "LOAD k, t.k\nLOAD v, t.v\nNE m, v, 'c'\nIDX i, m\nGATHER a, k, i\nGATHER b, v, i\nOUT a, b\n"
        self.assertIsNotNone(check(orig, bad))

    def test_stable_resort_keeps_prior_order_among_ties(self):
        # sort by v DESC, then stably by k: ties on k must stay in v DESC order
        orig = ("LOAD k, t.k\nLOAD v, t.v\nSORT p, v DESC NF\nGATHER a, k, p\nGATHER b, v, p\n"
                "SORT q, a ASC NF\nGATHER x, a, q\nGATHER y, b, q\nOUT x, y\n")
        good = ("LOAD k, t.k\nLOAD v, t.v\nSORT p, k ASC NF, v DESC NF\n"
                "GATHER a, k, p\nGATHER b, v, p\nOUT a, b\n")
        bad = ("LOAD k, t.k\nLOAD v, t.v\nSORT p, k ASC NF, v ASC NF\n"
               "GATHER a, k, p\nGATHER b, v, p\nOUT a, b\n")
        self.assertIsNone(check(orig, good))
        self.assertIsNotNone(check(orig, bad))

    def test_topk_ties_at_cut(self):
        # TOPK 3 by k ASC NF: NULL, 1, 1 -> the k=1 tie group is complete; k=2 rows excluded
        orig = ("LOAD k, t.k\nLOAD v, t.v\nTOPK p, 2, k ASC NL\n"
                "GATHER a, k, p\nGATHER b, v, p\nOUT a, b\n")
        # k=1 rows are b and e; any order is fine
        good = ("LOAD k, t.k\nLOAD v, t.v\nTOPK p, 2, k ASC NL, v DESC NF\n"
                "GATHER a, k, p\nGATHER b, v, p\nOUT a, b\n")
        self.assertIsNone(check(orig, good))
        bad = ("LOAD k, t.k\nLOAD v, t.v\nTOPK p, 2, k DESC NL\n"
               "GATHER a, k, p\nGATHER b, v, p\nOUT a, b\n")
        self.assertIsNotNone(check(orig, bad))

    def test_group_after_sort_ordered_by_first_row(self):
        # unsorted group order is 2, 1, NULL (first appearance); sorted is 1, 2, NULL
        orig = ("LOAD k, t.k\nLOAD v, t.v\nSORT p, k ASC NL\nGATHER a, k, p\n"
                "GROUP g, a\nGFIRST f, g\nGATHER key, a, f\nGCOUNT n, g\nOUT key, n\n")
        info = order.instrument(orig)
        self.assertTrue(info.ordered)
        unordered = "LOAD k, t.k\nGROUP g, k\nGFIRST f, g\nGATHER key, k, f\nGCOUNT n, g\nOUT key, n\n"
        self.assertIsNotNone(check(orig, unordered))

    def test_right_side_of_join_drops_order(self):
        orig = ("LOAD k, t.k\nSORT p, k ASC NF\nGATHER a, k, p\nLOAD k2, t.k\n"
                "HJOIN li, ri, k2, a\nGATHER x, a, ri\nOUT x\n")
        self.assertFalse(order.instrument(orig).ordered)

    def test_examples_instrument_and_run(self):
        data = json.loads(Path(os.path.join(ROOT, "examples", "data.json")).read_text())
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            text = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            info = order.instrument(text)
            res = run(info.program, data)
            exp = json.loads(Path(os.path.join(ROOT, "examples", "expected", name[:-5] + ".json")).read_text())
            self.assertEqual([r[:info.ncols] for r in res["rows"]], exp["rows"], name)


class Parser(unittest.TestCase):
    def test_comments_and_strings(self):
        p = ir.parse("load a, t.s ; c\nEQ m, a, 'x;y, ''z'''  ; comment\nout m\n")
        self.assertEqual([i.op for i in p], ["LOAD", "EQ", "OUT"])
        self.assertEqual(p[1].args, ["m", "a", "'x;y, ''z'''"])

    def test_roundtrip_examples(self):
        data = os.path.join(ROOT, "examples", "data.json")
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = os.path.join(ROOT, "examples", "programs", name)
            with tempfile.NamedTemporaryFile("w", suffix=".mini", delete=False) as f:
                f.write(ir.render(ir.parse(Path(src).read_text())))
            a = subprocess.run([MINIVM, src, data], capture_output=True, text=True).stdout
            b = subprocess.run([MINIVM, f.name, data], capture_output=True, text=True).stdout
            os.unlink(f.name)
            self.assertEqual(json.loads(a), json.loads(b), name)


if __name__ == "__main__":
    unittest.main()
