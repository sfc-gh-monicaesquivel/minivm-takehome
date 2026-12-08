"""Unit tests for the dependency model and each optimizer rule.

Each rule is tested on small programs for (1) its intended rewrite and
(2) the cases where it must NOT fire. Behavior is checked by running the
original and the rewritten program through bin/minivm on several table sets
and comparing them with the evaluator's rules (compare.py / order.py).
"""
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from minivm import compare, deps, ir, order  # noqa: E402
from minivm.optimizer import optimize  # noqa: E402
from minivm.schema import Schema  # noqa: E402
from minivm.validate import static_problems  # noqa: E402

MINIVM = os.path.join(ROOT, "bin", "minivm")
SCHEMA_PATH = os.path.join(ROOT, "examples", "schema.json")
DATA_PATH = os.path.join(ROOT, "examples", "data.json")

T = {"t": {"columns": [{"name": "k", "type": "INT"}, {"name": "v", "type": "STR"},
                       {"name": "x", "type": "NUM"}],
           "rows": [[2, "a", "1.5"], [1, "b", None], [2, "c", "0"], [None, "d", "7.25"],
                    [1, "e", "-2"], [3, "ab ", "10"]]}}


def run(text, tables):
    with tempfile.TemporaryDirectory() as d:
        p, t = os.path.join(d, "p.mini"), os.path.join(d, "t.json")
        Path(p).write_text(text)
        Path(t).write_text(json.dumps(tables) if isinstance(tables, dict) else Path(tables).read_text())
        r = subprocess.run([MINIVM, p, t], capture_output=True, text=True)
        return (json.loads(r.stdout), None) if r.returncode == 0 else (None, r.stderr)


def text_of(prog):
    return prog if isinstance(prog, str) else ir.render(prog)


class Behaves(unittest.TestCase):
    """Helpers: assert that a rewrite is equivalent and cheaper on given data."""

    def assertEquivalent(self, orig, new, tables=T):
        orig, new = text_of(orig), text_of(new)
        self.assertEqual(static_problems(new, len(ir.parse(orig)[-1].args)), [], new)
        info = order.instrument(orig)
        o, oerr = run(info.program, tables)
        if o is None:
            return                                         # original errors: anything goes
        n, nerr = run(new, tables)
        self.assertIsNotNone(n, f"rewrite errors where the original doesn't: {nerr}\n{new}")
        ranks = [r[info.ncols] for r in o["rows"]] if info.ordered else None
        diff = compare.compare(o, n, info.ordered, info.cut, info.ncols, ranks)
        self.assertIsNone(diff, f"{diff}\n--- original\n{orig}--- rewrite\n{new}")

    def cycles(self, text, tables=T):
        res, err = run(text_of(text), tables)
        self.assertIsNotNone(res, err)
        return res["cycles"]


class DependencyModel(Behaves):
    def test_ssa_renames_overwritten_registers(self):
        prog = ir.parse("LOAD a, t.k\nADD a, a, 1\nGT m, a, 2\nOUT a, m\n")
        ssa = deps.to_ssa(prog)
        defined = [deps.dests(i) for i in ssa[:-1]]
        self.assertEqual(len({d[0] for d in defined}), 3, ir.render(ssa))
        self.assertEqual(ssa[1].args[1], "a")             # ADD reads the first a
        self.assertEqual(ssa[-1].args[0], ssa[1].args[0])  # OUT reads the second
        self.assertEquivalent(ir.render(prog), ssa)

    def test_ssa_sort_keys_and_join_same_register(self):
        src = ("LOAD k, t.k\nLOAD k, t.k\nSORT p, k DESC NL\nGATHER k, k, p\n"
               "HJOIN j, j, k, k\nGATHER v, k, j\nOUT v\n")
        ssa = deps.to_ssa(ir.parse(src))
        self.assertEqual(ssa[4].args[0], ssa[4].args[1])  # li == ri stays one register
        self.assertEquivalent(src, ssa)

    def test_live_set(self):
        prog = deps.to_ssa(ir.parse("LOAD a, t.k\nLOAD b, t.v\nUPPER u, b\nOUT a\n"))
        self.assertEqual(deps.Graph(prog).live(), {0, 3})

    def test_examples_round_trip_through_ssa(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            ssa = deps.to_ssa(ir.parse(src))
            a, _ = run(src, DATA_PATH)
            b, _ = run(ir.render(ssa), DATA_PATH)
            self.assertEqual(a, b, name)                   # same rows, same cycles


class DeadCode(Behaves):
    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["dce"])

    def test_removes_unused(self):
        src = "LOAD a, t.k\nLOAD b, t.v\nUPPER u, b\nLEN n, u\nOUT a\n"
        new = self.opt(src)
        self.assertEqual(new, "LOAD a, t.k\nOUT a\n")
        self.assertEquivalent(src, new)
        self.assertLess(self.cycles(new), self.cycles(src))

    def test_keeps_everything_that_reaches_out(self):
        src = "LOAD k, t.k\nGT m, k, 1\nIDX i, m\nLOAD v, t.v\nGATHER w, v, i\nOUT w\n"
        self.assertEqual(self.opt(src), ir.render(ir.parse(src)))

    def test_overwritten_register_old_value_dead(self):
        # the first `a` is overwritten before any use: its LOAD is dead
        src = "LOAD a, t.v\nLOAD a, t.k\nOUT a\n"
        new = self.opt(src)
        self.assertEqual(len(ir.parse(new)), 2)
        self.assertEquivalent(src, new)

    def test_unused_error_may_be_removed(self):
        # DIV by zero errors in the original, so anything goes; removing it is fine
        src = "LOAD k, t.k\nDIV z, 1, 0\nOUT k\n"
        self.assertNotIn("DIV", self.opt(src))

    def test_examples(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            new = self.opt(src)
            self.assertEquivalent(src, new, DATA_PATH)
            self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH), name)


class CommonSubexpressions(Behaves):
    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["cse", "dce"])

    def test_duplicate_load_and_gather(self):
        src = ("LOAD a, t.k\nLOAD b, T.K\nGT m, a, 1\nIDX i, m\n"
               "GATHER x, a, i\nGATHER y, b, i\nOUT x, y\n")
        new = self.opt(src)
        self.assertEqual(sum(i.op == "LOAD" for i in ir.parse(new)), 1, new)
        self.assertEqual(sum(i.op == "GATHER" for i in ir.parse(new)), 1, new)
        self.assertEquivalent(src, new)
        self.assertLess(self.cycles(new), self.cycles(src))

    def test_symmetric_operands(self):
        src = "LOAD a, t.k\nLOAD b, t.x\nADD s, a, b\nADD r, b, a\nOUT s, r\n"
        new = self.opt(src)
        self.assertEqual(sum(i.op == "ADD" for i in ir.parse(new)), 1, new)
        self.assertEquivalent(src, new)

    def test_must_not_merge(self):
        cases = [
            "LOAD a, t.k\nGT m, a, 1\nGT n, a, 2\nOUT m, n\n",            # different literal
            "LOAD a, t.k\nSUB m, a, 1\nSUB n, 1, a\nOUT m, n\n",          # not symmetric
            "LOAD a, t.x\nADD m, a, 1.0\nADD n, a, 1.00\nOUT m, n\n",     # different scale
            "LOAD a, t.k\nSORT p, a ASC NF\nSORT q, a ASC NL\nOUT p, q\n",  # different NULL order
            "LOAD a, t.k\nHJOIN l, r, a, a\nHJOIN j, j, a, a\nOUT l, j\n",  # li == ri differs
            "LOAD a, t.k\nHJOIN l, r, a, a\nHJOIN l2, r2, a, a, NULLEQ\nOUT l, l2\n",
        ]
        for src in cases:
            new = self.opt(src)
            self.assertEqual(len(ir.parse(new)), len(ir.parse(src)), f"merged wrongly:\n{new}")
            self.assertEquivalent(src, new)

    def test_overwritten_registers_are_not_confused(self):
        # q0002 reuses t19_f; same text, different values
        src = "LOAD a, t.k\nGT f, a, 1\nLOAD a, t.x\nGT g, a, 1\nOUT f, g\n"
        new = self.opt(src)
        self.assertEqual(sum(i.op == "GT" for i in ir.parse(new)), 2, new)
        self.assertEquivalent(src, new)

    def test_examples(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            new = self.opt(src)
            self.assertEquivalent(src, new, DATA_PATH)
            self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH), name)


class GatherFolding(Behaves):
    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["gather_fold", "dce"])

    SRC = ("LOAD k, t.k\nLOAD v, t.v\nLOAD x, t.x\n"
           "SORT p, k DESC NL\nGATHER k1, k, p\nGATHER v1, v, p\nGATHER x1, x, p\n"
           "GT m, k1, 1\nIDX i, m\nGATHER k2, k1, i\nGATHER v2, v1, i\nGATHER x2, x1, i\nOUT k2, v2, x2\n")

    def test_chain_folded_and_cheaper(self):
        new = self.opt(self.SRC)
        prog = ir.parse(new)
        # k1 is still needed for the filter; v1 and x1 are folded away
        self.assertEqual(sum(i.op == "GATHER" for i in prog), 5, new)
        self.assertEquivalent(self.SRC, new)
        self.assertLess(self.cycles(new), self.cycles(self.SRC))

    def test_three_level_chain(self):
        src = ("LOAD k, t.k\nLOAD v, t.v\nIOTA a, k\nSLICE b, a, 4\nSORT c, b DESC NF\n"
               "GATHER v1, v, a\nGATHER v2, v1, b\nGATHER v3, v2, c\n"
               "GATHER k1, k, a\nGATHER k2, k1, b\nGATHER k3, k2, c\nOUT v3, k3\n")
        new = self.opt(src)
        self.assertEquivalent(src, new)
        self.assertLess(self.cycles(new), self.cycles(src))

    def test_single_column_not_folded_when_not_worth_it(self):
        src = "LOAD v, t.v\nIOTA a, v\nGATHER v1, v, a\nSLICE b, a, 2\nGATHER v2, v1, b\nOUT v2\n"
        new = self.opt(src)
        self.assertEquivalent(src, new)
        self.assertLessEqual(self.cycles(new), self.cycles(src))

    def test_out_of_range_still_errors_when_original_does(self):
        # j indexes past the end of s: the original errors, so the rewrite may do anything,
        # but on valid data the rewrite must not start failing
        src = ("LOAD k, t.k\nLOAD v, t.v\nIDX i, k\nGATHER a, v, i\nGATHER b, k, i\n"
               "IOTA j, k\nGATHER a2, a, j\nGATHER b2, b, j\nOUT a2, b2\n")
        new = self.opt(src)
        self.assertEquivalent(src, new)                 # skipped if the original errors
        tables = {"t": {"columns": T["t"]["columns"], "rows": []}}
        self.assertEquivalent(src, new, tables)          # empty table: valid, must agree

    def test_examples(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            new = self.opt(src)
            self.assertEquivalent(src, new, DATA_PATH)
            self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH), name)


class Sinking(Behaves):
    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["sink", "cse2", "dce2"])

    def test_string_work_moves_after_filter(self):
        src = ("LOAD v, orders.o_note\nLOAD st, orders.o_status\nLOAD a, orders.o_amt\n"
               "NVL n, v, ''\nCAT c, n, ' / '\nCAT c2, c, st\nUPPER u, c2\n"
               "GT m, a, 800\nIDX i, m\nGATHER o, u, i\nOUT o\n")
        new = self.opt(src)
        prog = ir.parse(new)
        idx_pos = next(k for k, x in enumerate(prog) if x.op == "IDX")
        cat_pos = [k for k, x in enumerate(prog) if x.op == "CAT"]
        self.assertTrue(all(k > idx_pos for k in cat_pos), new)
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLess(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH))

    def test_not_sunk_when_value_used_unfiltered(self):
        # u is also output in full, so computing it once on all rows is cheaper
        src = ("LOAD v, t.v\nLOAD k, t.k\nUPPER u, v\nGT m, k, 1\nIDX i, m\n"
               "GATHER o, u, i\nOUT u\n")
        new = self.opt(src)
        self.assertEqual(sum(x.op == "UPPER" for x in ir.parse(new)), 1, new)
        self.assertEquivalent(src, new)

    def test_no_new_errors(self):
        # DIV fails on the row with x = 0, which the filter removes: the original
        # divides every row and fails; the rewrite would only divide kept rows.
        # Anything goes when the original fails, but on data where it succeeds
        # both must agree.
        src = ("LOAD x, t.x\nLOAD k, t.k\nDIV q, 10, x\nGT m, k, 1\nIDX i, m\n"
               "GATHER o, q, i\nOUT o\n")
        new = self.opt(src)
        self.assertEquivalent(src, new)
        ok = {"t": {"columns": T["t"]["columns"], "rows": [[2, "a", "4"], [1, "b", None], [3, "c", "-5"]]}}
        self.assertEquivalent(src, new, ok)

    def test_gather_by_itself_left_alone(self):
        src = "LOAD k, t.k\nIOTA p, k\nADD s, p, 0\nGATHER o, s, s\nOUT o\n"
        new = self.opt(src)
        self.assertEquivalent(src, new)

    def test_through_join_and_sort(self):
        src = ("LOAD lp, lines.l_prod\nLOAD pid, products.p_id\nLOAD pn, products.p_name\n"
               "UPPER up, pn\nCAT lab, up, ' (product)'\nHJOIN li, ri, lp, pid\nGATHER g, lab, ri\n"
               "TOPK t, 3, g ASC NF\nGATHER o, g, t\nOUT o\n")
        new = self.opt(src)
        self.assertEquivalent(src, new, DATA_PATH)

    def test_examples(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            new = self.opt(src)
            self.assertEquivalent(src, new, DATA_PATH)


class Constraints(Behaves):
    """D5. Uses the example schema: lines is sorted by (l_order, l_no) with key (l_order, l_no),
    l_qty is not_null with check [1, 500], suppliers.s_rating has check [1, 5] but is nullable,
    categories.k_name is not_null."""

    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["constraints", "dce"])

    def test_sort_matching_sorted_constraint_is_dropped(self):
        src = ("LOAD o, lines.l_order\nLOAD n, lines.l_no\nLOAD q, lines.l_qty\n"
               "SORT p, o ASC NF, n ASC NF\nGATHER a, o, p\nGATHER b, n, p\nGATHER c, q, p\nOUT a, b, c\n")
        new = self.opt(src)
        self.assertNotIn("SORT", new)
        self.assertNotIn("GATHER", new)
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLess(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH))

    def test_sort_prefix_also_identity(self):
        src = "LOAD o, lines.l_order\nLOAD q, lines.l_qty\nSORT p, o ASC NF\nGATHER c, q, p\nOUT c\n"
        new = self.opt(src)
        self.assertNotIn("SORT", new)
        self.assertEquivalent(src, new, DATA_PATH)

    def test_sort_kept_when_not_matching(self):
        cases = [
            "LOAD o, lines.l_order\nLOAD n, lines.l_no\nSORT p, n ASC NF, o ASC NF\nGATHER c, o, p\nOUT c\n",
            "LOAD o, lines.l_order\nSORT p, o DESC NF\nGATHER c, o, p\nOUT c\n",
            "LOAD o, orders.o_id\nSORT p, o ASC NF\nGATHER c, o, p\nOUT c\n",          # orders has no sorted
            "LOAD o, lines.l_order\nGT m, o, 3\nIDX i, m\nGATHER o2, o, i\nSORT p, o2 ASC NF\n"
            "GATHER c, o2, p\nOUT c\n",                                                 # not a direct LOAD
        ]
        for src in cases:
            new = self.opt(src)
            self.assertIn("SORT", new, src)
            self.assertEquivalent(src, new, DATA_PATH)

    def test_check_on_not_null_column_drops_filter(self):
        src = ("LOAD q, lines.l_qty\nLOAD o, lines.l_order\nGE m, q, 1\nIDX i, m\n"
               "GATHER a, o, i\nGATHER b, q, i\nOUT a, b\n")
        new = self.opt(src)
        self.assertNotIn("GE", new)
        self.assertNotIn("IDX", new)
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLess(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH))

    def test_check_on_nullable_column_keeps_filter(self):
        # s_rating has check [1, 5] but no not_null: NULL ratings are filtered by GE
        src = "LOAD r, suppliers.s_rating\nLOAD s, suppliers.s_id\nGE m, r, 1\nIDX i, m\nGATHER a, s, i\nOUT a\n"
        new = self.opt(src)
        self.assertIn("GE", new)
        tables = {"suppliers": {"columns": [{"name": "s_id", "type": "INT"}, {"name": "s_rating", "type": "INT"}],
                                "rows": [[1, None], [2, 3]]}}
        self.assertEquivalent(src, new, tables)

    def test_check_that_does_not_imply_the_filter(self):
        for cmp_ in ("GE m, q, 2", "GT m, q, 1", "LT m, q, 500", "EQ m, q, 1", "LE m, q, 499"):
            src = f"LOAD q, lines.l_qty\n{cmp_}\nIDX i, m\nGATHER a, q, i\nOUT a\n"
            new = self.opt(src)
            self.assertIn("IDX", new, cmp_)
            self.assertEquivalent(src, new, DATA_PATH)

    def test_literal_on_the_left_and_and(self):
        src = ("LOAD q, lines.l_qty\nLOAD o, lines.l_order\nLE m, 1, q\nGT n, o, 5\nAND x, n, m\n"
               "IDX i, x\nGATHER a, o, i\nOUT a\n")
        new = self.opt(src)
        self.assertNotIn("AND", new)
        self.assertEquivalent(src, new, DATA_PATH)

    def test_nvl_on_not_null_column(self):
        src = "LOAD k, categories.k_name\nNVL a, k, ''\nOUT a\n"
        self.assertNotIn("NVL", self.opt(src))
        self.assertEquivalent(src, self.opt(src), DATA_PATH)
        src2 = "LOAD p, products.p_name\nNVL a, p, ''\nOUT a\n"                        # nullable
        self.assertIn("NVL", self.opt(src2))

    def test_examples(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            new = self.opt(src)
            self.assertEquivalent(src, new, DATA_PATH)
            self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH), name)


class FilterBeforeSort(Behaves):
    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["filter_sort", "dce"])

    SRC = ("LOAD id, orders.o_id\nLOAD d, orders.o_date\nLOAD a, orders.o_amt\n"
           "SORT p, a DESC NL, id ASC NF\nGATHER id1, id, p\nGATHER d1, d, p\nGATHER a1, a, p\n"
           "YEAR y, d1\nEQ m1, y, 2023\nMONTH mo, d1\nEQ m2, mo, 7\nAND m, m1, m2\nIDX i, m\n"
           "GATHER r1, id1, i\nGATHER r2, a1, i\nOUT r1, r2\n")

    def test_filter_moves_before_sort(self):
        new = self.opt(self.SRC)
        prog = ir.parse(new)
        self.assertLess(next(k for k, x in enumerate(prog) if x.op == "IDX"),
                        next(k for k, x in enumerate(prog) if x.op == "SORT"), new)
        self.assertEqual(sum(x.op == "SORT" for x in prog), 1)
        for data in (DATA_PATH, T):
            pass
        self.assertEquivalent(self.SRC, new, DATA_PATH)
        self.assertLess(self.cycles(new, DATA_PATH), self.cycles(self.SRC, DATA_PATH))

    def test_ties_keep_their_order(self):
        # many equal sort keys: stable order must be the same either way
        src = ("LOAD k, t.k\nLOAD v, t.v\nLOAD x, t.x\nSORT p, k ASC NL\nGATHER k1, k, p\n"
               "GATHER v1, v, p\nGATHER x1, x, p\nNE m, v1, 'c'\nIDX i, m\nGATHER a, v1, i\nGATHER b, k1, i\nOUT a, b\n")
        new = self.opt(src)
        self.assertLess(new.index("IDX"), new.index("SORT"), new)
        tables = {"t": {"columns": T["t"]["columns"],
                        "rows": [[1, "a", "0"], [1, "b", "0"], [None, "c", "0"], [1, "d", "0"], [None, "e", "0"]]}}
        self.assertEquivalent(src, new, tables)
        self.assertEquivalent(src, new)

    def test_sort_used_elsewhere_is_left_alone(self):
        src = ("LOAD k, t.k\nLOAD v, t.v\nSORT p, k ASC NF\nGATHER k1, k, p\nGATHER v1, v, p\n"
               "GT m, k1, 1\nIDX i, m\nGATHER a, v1, i\nOUT a, v1\n")
        new = self.opt(src)
        self.assertEqual(new.index("SORT") < new.index("IDX"), True, new)
        self.assertEquivalent(src, new)

    def test_columns_of_other_lengths_are_left_alone(self):
        # x has more rows than the sort key: filtering x first could index past the keys
        src = ("LOAD k, suppliers.s_id\nLOAD x, orders.o_amt\nSORT p, k ASC NF\nGATHER x1, x, p\n"
               "GT m, x1, 100\nIDX i, m\nGATHER a, x1, i\nOUT a\n")
        new = self.opt(src)
        self.assertLess(new.index("SORT"), new.index("IDX"), new)
        self.assertEquivalent(src, new, DATA_PATH)

    def test_examples(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            new = self.opt(src)
            self.assertEquivalent(src, new, DATA_PATH)
            self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH), name)


class SelfJoinAggregate(Behaves):
    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["selfjoin_agg", "dce"])

    # k: keys with NULLs, 1 vs 1.00 (equal), trailing space (not equal); x: values with NULLs
    TT = {"t": {"columns": [{"name": "k", "type": "NUM"}, {"name": "s", "type": "STR"},
                            {"name": "x", "type": "INT"}, {"name": "id", "type": "INT"}],
                "rows": [["1", "a", 5, 1], ["1.00", "a ", None, 2], [None, "b", 7, 3], ["2", "a", 3, 4],
                         [None, None, 9, 5], ["1.0", "b", 8, 6], ["2", None, None, 7]]}}
    EMPTY = {"t": {"columns": TT["t"]["columns"], "rows": []}}

    def shape(self, agg, key="k", nulleq=""):
        a = f"{agg} a, g, v" if agg != "GCOUNT" else "GCOUNT a, g"
        return (f"LOAD k, t.{key}\nLOAD x, t.x\nLOAD id, t.id\nHJOIN l, r, k, k{nulleq}\n"
                f"GATHER v, x, r\nGROUP g, l\n{a}\nGFIRST f, g\nGATHER pos, l, f\n"
                f"GATHER oid, id, pos\nOUT oid, a\n")

    def test_every_aggregate_and_key_kind(self):
        for agg in ("GMAX", "GMIN", "GSUM", "GCOUNTV", "GCOUNT"):
            for key in ("k", "s"):
                for nulleq in ("", ", NULLEQ"):
                    src = self.shape(agg, key, nulleq)
                    new = self.opt(src)
                    self.assertNotIn("JOIN", new, src)
                    for tables in (self.TT, self.EMPTY):
                        self.assertEquivalent(src, new, tables)
                    self.assertLess(self.cycles(new, self.TT), self.cycles(src, self.TT), src)

    def test_q0006(self):
        src = Path(os.path.join(ROOT, "examples", "programs", "q0006.mini")).read_text()
        new = optimize(src, Schema(SCHEMA_PATH))
        self.assertNotIn("JOIN", new)
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLess(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH) / 2)

    def test_must_not_fire(self):
        cases = [
            # different keys on the two sides: not a self-join
            "LOAD k, t.k\nLOAD j, t.x\nLOAD x, t.x\nHJOIN l, r, k, j\nGATHER v, x, r\nGROUP g, l\n"
            "GMAX a, g, v\nOUT a\n",
            # the pair positions are output: they are needed
            "LOAD k, t.k\nLOAD x, t.x\nHJOIN l, r, k, k\nGATHER v, x, r\nGROUP g, l\n"
            "GMAX a, g, v\nOUT l\n",
            # the partner column is used outside the aggregate
            "LOAD k, t.k\nLOAD x, t.x\nHJOIN l, r, k, k\nGATHER v, x, r\nGROUP g, l\n"
            "GMAX a, g, v\nOUT v\n",
            # grouped by something other than the left positions
            "LOAD k, t.k\nLOAD x, t.x\nHJOIN l, r, k, k\nGATHER v, x, r\nGROUP g, r\n"
            "GMAX a, g, v\nOUT a\n",
        ]
        for src in cases:
            new = self.opt(src)
            self.assertIn("JOIN", new, src)
            self.assertEquivalent(src, new, self.TT)

    def test_partner_column_of_another_length_is_left_alone(self):
        # x is from another table: GATHER x, r could fail; the rewrite must not change that
        src = ("LOAD k, t.k\nLOAD x, u.y\nHJOIN l, r, k, k\nGATHER v, x, r\nGROUP g, l\n"
               "GMAX a, g, v\nOUT a\n")
        new = self.opt(src)
        self.assertIn("JOIN", new)

    def test_examples(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            new = self.opt(src)
            self.assertEquivalent(src, new, DATA_PATH)
            self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH), name)


class SortElimination(Behaves):
    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["sort_elim", "constraints", "dce"])

    TT = SelfJoinAggregate.TT

    HEAD = ("LOAD k, t.k\nLOAD x, t.x\nLOAD id, t.id\nSORT p, x DESC NL, id ASC NF\n"
            "GATHER k1, k, p\nGATHER x1, x, p\nGATHER i1, id, p\n")

    def test_total_after_sort_drops_the_sort(self):
        # q0004's shape: sort -> filter -> one-row totals
        src = self.HEAD + ("GT m, x1, 3\nIDX i, m\nGATHER x2, x1, i\nGALL g, x2\n"
                           "GSUM s, g, x2\nGCOUNT n, g\nGMIN lo, g, x2\nGMAX hi, g, x2\nOUT s, n, lo, hi\n")
        new = self.opt(src)
        self.assertNotIn("SORT", new)
        for tables in (self.TT, SelfJoinAggregate.EMPTY):
            self.assertEquivalent(src, new, tables)
        self.assertLess(self.cycles(new, self.TT), self.cycles(src, self.TT))

    def test_join_after_unused_sort(self):
        src = (self.HEAD + "LOAD k2, t.k\nLOAD id2, t.id\nHJOIN l, r, k1, k2\nGATHER a, i1, l\n"
               "GATHER b, id2, r\nGALL g, a\nGSUM s, g, a\nGCOUNT n, g\nOUT s, n\n")
        new = self.opt(src)
        self.assertNotIn("SORT", new)
        self.assertEquivalent(src, new, self.TT)

    def test_must_keep_the_sort(self):
        cases = {
            "order reaches OUT": self.HEAD + "OUT i1, x1\n",
            "TOPK picks rows": self.HEAD + "SLICE a, i1, 2\nOUT a\n",
            "GFIRST picks a row": self.HEAD + "GROUP g, k1\nGFIRST f, g\nGATHER a, i1, f\nOUT a\n",
            "GID numbers groups": self.HEAD + "GROUP g, k1\nGID d, g\nOUT d\n",
            "positions output": self.HEAD + "GT m, x1, 3\nIDX i, m\nOUT i\n",
            "mixed with unsorted rows": self.HEAD + "ADD z, x1, x\nGALL g, z\nGSUM s, g, z\nOUT s\n",
            "later stable sort's ties": self.HEAD + "SORT q, k1 ASC NF\nGATHER a, i1, q\nOUT a\n",
            # GROUP numbers groups by first appearance in the sorted order, so the
            # output's group order comes from the sort: the program specifies it
            "groups in sorted order": self.HEAD + "GROUP g, k1\nGSUM s, g, x1\nGCOUNT n, g\nOUT s, n\n",
        }
        for why, src in cases.items():
            new = self.opt(src)
            self.assertIn("SORT p", new.replace("__", ""), f"{why}:\n{new}")
            self.assertEquivalent(src, new, self.TT)

    def test_q0004(self):
        src = Path(os.path.join(ROOT, "examples", "programs", "q0004.mini")).read_text()
        new = optimize(src, Schema(SCHEMA_PATH))
        self.assertNotIn("SORT", new)
        self.assertEquivalent(src, new, DATA_PATH)

    def test_examples(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "examples", "programs"))):
            src = Path(os.path.join(ROOT, "examples", "programs", name)).read_text()
            new = self.opt(src)
            self.assertEquivalent(src, new, DATA_PATH)
            self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH), name)


class JoinChoice(Behaves):
    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["join_choice"])

    @staticmethod
    def big_tables(n_left, n_right, null_every=0):
        rows = lambda n, off: [[(None if null_every and i % null_every == 0 else f"r{i % 7}"), i + off]
                               for i in range(n)]
        col = [{"name": "k", "type": "STR"}, {"name": "v", "type": "INT"}]
        return {"customers": {"columns": [{"name": "c_region", "type": "STR"}, {"name": "c_id", "type": "INT"}],
                              "rows": rows(n_left, 0)},
                "suppliers": {"columns": [{"name": "s_region", "type": "STR"}, {"name": "s_id", "type": "INT"}],
                              "rows": rows(n_right, 1000)}}

    SRC = ("LOAD a, customers.c_region\nLOAD x, customers.c_id\nLOAD b, suppliers.s_region\n"
           "LOAD y, suppliers.s_id\n{op} l, r, a, b{flag}\nGATHER p, x, l\nGATHER q, y, r\nOUT p, q\n")

    def test_nljoin_becomes_hjoin_on_larger_tables(self):
        # customers has 12 rows and suppliers 3 in the stats; t04's shape
        src = Path(os.path.join(ROOT, "tests", "programs", "t04_nljoin_nulleq.mini")).read_text()
        new = self.opt(src)
        self.assertIn("HJOIN", new)
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLess(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH))

    def test_same_results_with_and_without_nulleq(self):
        for flag in ("", ", NULLEQ"):
            src = self.SRC.format(op="NLJOIN", flag=flag)
            new = src.replace("NLJOIN", "HJOIN")
            for tables in (self.big_tables(40, 30, null_every=4), self.big_tables(0, 5),
                           self.big_tables(3, 0)):
                self.assertEquivalent(src, new, tables)
                self.assertEquivalent(new, src, tables)

    def test_errors_are_the_same(self):
        # STR keys against INT keys: both algorithms must fail
        src = ("LOAD a, customers.c_region\nLOAD b, suppliers.s_id\nNLJOIN l, r, a, b\nOUT l\n")
        tables = self.big_tables(3, 3)
        a, aerr = run(src, tables)
        b, berr = run(src.replace("NLJOIN", "HJOIN"), tables)
        self.assertIsNone(a)
        self.assertIsNone(b)

    def test_tiny_table_prefers_nljoin(self):
        # categories has 4 rows: pairing 86 lines with 4 categories by NLJOIN is cheaper
        src = ("LOAD c, lines.l_prod\nLOAD k, products.p_id\nLOAD n, products.p_name\n"
               "HJOIN l, r, c, k\nGATHER a, n, r\nOUT a\n")
        new = self.opt(src)
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH))
        src2 = ("LOAD c, products.p_cat\nLOAD k, categories.k_id\nLOAD n, categories.k_name\n"
                "HJOIN l, r, c, k\nGATHER a, n, r\nOUT a\n")
        new2 = self.opt(src2)
        self.assertIn("NLJOIN", new2)
        self.assertEquivalent(src2, new2, DATA_PATH)
        self.assertLess(self.cycles(new2, DATA_PATH), self.cycles(src2, DATA_PATH))

    def test_every_switch_is_cheaper_on_the_examples(self):
        for d in ("examples/programs", "tests/programs"):
            for name in sorted(os.listdir(os.path.join(ROOT, d))):
                if not name.endswith(".mini") or name.startswith("u01"):
                    continue
                src = Path(os.path.join(ROOT, d, name)).read_text()
                new = self.opt(src)
                self.assertEquivalent(src, new, DATA_PATH)
                self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH), name)


class TopK(Behaves):
    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["topk", "constraints", "dce"])

    TT = SelfJoinAggregate.TT
    HEAD = ("LOAD k, t.k\nLOAD x, t.x\nLOAD id, t.id\nLOAD s, t.s\n"
            "SORT p, x DESC NL, id ASC NF\nGATHER a, id, p\nGATHER b, s, p\n")

    def test_slice_moves_before_the_gathers(self):
        # payments has 31 rows: TOPK isn't guaranteed cheaper there (measured 537 vs 489 for
        # the top 4), so the SORT stays, but only 4 values per column are gathered
        src = ("LOAD id, payments.y_id\nLOAD am, payments.y_amt\nLOAD mt, payments.y_method\n"
               "SORT p, am DESC NL, id ASC NF\nGATHER a, id, p\nGATHER b, mt, p\n"
               "SLICE a2, a, 4\nSLICE b2, b, 4\nOUT a2, b2\n")
        new = self.opt(src)
        self.assertIn("SORT", new)
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLess(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH))

    def test_topk_only_where_never_slower(self):
        from minivm.passes.topk import _topk_never_slower
        self.assertFalse(_topk_never_slower(4, 31, 1))
        self.assertTrue(_topk_never_slower(1, 8000, 1))
        # the case the bound allows really is cheaper, on adversarial and random orders
        import random
        N = 8000
        for order in ("ascending", "random"):
            xs = list(range(N)) if order == "ascending" else random.Random(1).sample(range(N), N)
            tables = {"t": {"columns": [{"name": "x", "type": "INT"}], "rows": [[v] for v in xs]}}
            s = run("LOAD x, t.x\nSORT p, x DESC NL\nSLICE q, p, 1\nOUT q\n", tables)[0]
            t = run("LOAD x, t.x\nTOPK q, 1, x DESC NL\nOUT q\n", tables)[0]
            self.assertEqual(s["rows"], t["rows"])
            self.assertLess(t["cycles"], s["cycles"], order)

    def test_tiny_or_unknown_table_keeps_the_sort(self):
        # 7 rows and no stats for t: TOPK would cost more (measured 143 vs 130)
        src = self.HEAD + "SLICE a2, a, 2\nSLICE b2, b, 2\nOUT a2, b2\n"
        new = self.opt(src)
        self.assertIn("SORT", new)
        for tables in (self.TT, SelfJoinAggregate.EMPTY):
            self.assertEquivalent(src, new, tables)
        self.assertLessEqual(self.cycles(new, self.TT), self.cycles(src, self.TT))

    def test_ties_at_the_cut_are_the_same(self):
        # many equal keys: TOPK keeps exactly the rows SORT + SLICE keeps (docs: "the first n
        # positions of the order SORT would produce"), checked directly on minivm
        data = {"t": {"columns": [{"name": "id", "type": "INT"}, {"name": "am", "type": "NUM"}],
                      "rows": [[i + 1, "5.00" if i % 3 else "9.00"] for i in range(30)] + [[99, None]]}}
        for n in (1, 4, 10, 40):
            a = run(f"LOAD id, t.id\nLOAD am, t.am\nSORT p, am DESC NL\nSLICE q, p, {n}\n"
                    "GATHER r, id, q\nOUT r\n", data)[0]["rows"]
            b = run(f"LOAD id, t.id\nLOAD am, t.am\nTOPK q, {n}, am DESC NL\n"
                    "GATHER r, id, q\nOUT r\n", data)[0]["rows"]
            self.assertEqual(a, b, n)

    def test_slice_after_iota_and_gather(self):
        # q0007's shape: positions 0..n-1 of a filtered column
        src = ("LOAD id, t.id\nLOAD x, t.x\nGT m, x, 0\nIDX i, m\nGATHER a, id, i\nIOTA j, a\n"
               "SLICE j2, j, 2\nGATHER a2, a, j2\nOUT a2\n")
        new = self.opt(src)
        self.assertEquivalent(src, new, self.TT)
        self.assertLessEqual(self.cycles(new, self.TT), self.cycles(src, self.TT))

    def test_must_not_fire(self):
        cases = {
            "sorted positions used in full": self.HEAD + "SLICE a2, a, 2\nOUT a2, a\n",
            "different slice sizes": self.HEAD + "SLICE a2, a, 2\nSLICE b3, b, 3\nOUT a2, b3\n",
        }
        for why, src in cases.items():
            new = self.opt(src)
            self.assertIn("SORT", new, why)
            self.assertEquivalent(src, new, self.TT)

    def test_t09(self):
        src = Path(os.path.join(ROOT, "tests", "programs", "t09_if_fill.mini")).read_text()
        new = optimize(src, Schema(SCHEMA_PATH))
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLess(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH))


class ForeignKeyJoin(Behaves):
    """lines.l_prod is not_null and refs products.p_id (the key); lines.l_order refs orders.o_id;
    products.p_supp refs suppliers.s_id but is nullable."""

    def opt(self, src):
        return optimize(src, Schema(SCHEMA_PATH), passes=["fk_join", "constraints", "dce"])

    def test_group_keys_looked_up_instead_of_every_row(self):
        src = Path(os.path.join(ROOT, "tests", "programs", "t10_semi_join.mini")).read_text()
        new = optimize(src, Schema(SCHEMA_PATH))
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLess(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH))

    def test_left_positions_and_matched_key(self):
        src = ("LOAD lp, lines.l_prod\nLOAD lq, lines.l_qty\nLOAD pid, products.p_id\n"
               "LOAD pn, products.p_name\nHJOIN l, r, lp, pid\nGATHER q, lq, l\nGATHER k, pid, r\n"
               "GATHER n, pn, r\nOUT q, k, n\n")
        new = self.opt(src)
        prog = ir.parse(new)
        self.assertFalse(any(i.op == "GATHER" and i.args[1] == "lq" for i in prog), new)
        self.assertEquivalent(src, new, DATA_PATH)
        self.assertLessEqual(self.cycles(new, DATA_PATH), self.cycles(src, DATA_PATH))

    def test_on_generated_data(self):
        """Every lookup join must stay exact on data with the schema, including filtered left keys."""
        from minivm import datagen
        s = Schema(SCHEMA_PATH)
        src = ("LOAD lp, lines.l_prod\nLOAD lq, lines.l_qty\nGT m, lq, 3\nIDX i, m\nGATHER lp2, lp, i\n"
               "LOAD pid, products.p_id\nLOAD pn, products.p_name\nHJOIN l, r, lp2, pid\n"
               "GATHER k, pid, r\nGROUP g, k\nGFIRST f, g\nGCOUNT c, g\nGATHER rr, r, f\n"
               "GATHER name, pn, rr\nOUT name, c\n")
        new = optimize(src, s)
        self.assertNotEqual(ir.render(ir.parse(src)), new)
        for seed in range(15):
            for prof in ("small", "empty", "dupes", "nulls"):
                self.assertEquivalent(src, new, datagen.generate(s, seed, prof, src))

    def test_must_not_fire(self):
        cases = {
            # p_supp is nullable: NULL keys match nothing, so not every row has a partner
            "nullable foreign key": "LOAD ps, products.p_supp\nLOAD sid, suppliers.s_id\n"
                                    "HJOIN l, r, ps, sid\nLOAD pn, products.p_name\nGATHER a, pn, l\nOUT a\n",
            # o_cust has no refs constraint
            "no refs": "LOAD oc, orders.o_cust\nLOAD cid, customers.c_id\nHJOIN l, r, oc, cid\n"
                       "LOAD oi, orders.o_id\nGATHER a, oi, l\nOUT a\n",
            # right side is not the key (l_order is only part of lines' key)
            "right side not a key": "LOAD oi, orders.o_id\nLOAD lo, lines.l_order\nHJOIN l, r, oi, lo\n"
                                    "GATHER a, oi, l\nOUT a\n",
        }
        from minivm import datagen
        s = Schema(SCHEMA_PATH)
        for why, src in cases.items():
            new = self.opt(src)
            self.assertIn("JOIN", new, why)
            self.assertFalse("IOTA" in new and "JOIN" not in new, why)
            for seed in range(5):
                self.assertEquivalent(src, new, datagen.generate(s, seed, "nulls", src))


class Driver(unittest.TestCase):
    def test_invalid_input_is_returned_unchanged(self):
        for src in ("LOAD a, t.k\n", "garbage here\n", "OUT x\n"):
            self.assertEqual(optimize(src, None), src)

    def test_failing_pass_is_skipped(self):
        from minivm import passes
        saved = list(passes.PIPELINE)
        try:
            passes.PIPELINE[:] = [("boom", lambda p, s: 1 / 0),
                                  ("bad", lambda p, s: p[:-1])] + saved
            src = "LOAD a, t.k\nLOAD b, t.v\nOUT a\n"
            self.assertEqual(optimize(src, None, passes=["boom", "bad", "dce"]), "LOAD a, t.k\nOUT a\n")
        finally:
            passes.PIPELINE[:] = saved

    def test_time_limit_on_20000_instructions(self):
        """Worst cases for the 1 s limit: everything live and rewritable, and mostly dead."""
        import time
        chain = ["LOAD v, orders.o_note", "LOAD a, orders.o_amt", "GT m, a, 100", "IDX i, m",
                 "IOTA j, i", "GATHER x0, v, j"]
        k = 0
        while len(chain) < 19995:
            k += 1
            chain += [f"UPPER u{k}, x{k-1}", f"GATHER x{k}, u{k}, j"]
        chain.append(f"OUT x{k}")
        body = [l for l in Path(os.path.join(ROOT, "examples", "programs", "q0001.mini")).read_text().splitlines(True)
                if l.strip() and not l.lstrip().startswith(";")]
        dead = []
        for n in range(19900 // len(body)):
            dead += [l.replace(" r", f" b{n}r").replace(",r", f",b{n}r") for l in body[:-1]]
        dead.append(body[-1].replace(" r", f" b{n}r").replace(",r", f",b{n}r"))
        with tempfile.TemporaryDirectory() as d:
            for name, lines in (("chain", chain), ("dead", dead)):
                p = os.path.join(d, name + ".mini")
                with open(p, "w") as f:
                    f.write("\n".join(l.rstrip("\n") for l in lines) + "\n")
                t0 = time.monotonic()
                r = subprocess.run([os.path.join(ROOT, "optimize"), p, SCHEMA_PATH],
                                   capture_output=True, text=True)
                secs = time.monotonic() - t0
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertLess(secs, 1.0, f"{name}: {secs:.2f}s")
                self.assertEqual(static_problems(r.stdout, len(ir.parse(lines[-1])[0].args)), [])

    def test_cli(self):
        prog = os.path.join(ROOT, "examples", "programs", "q0001.mini")
        r = subprocess.run([os.path.join(ROOT, "optimize"), prog, SCHEMA_PATH],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(static_problems(r.stdout, 4), [])
        r = subprocess.run([os.path.join(ROOT, "optimize")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
