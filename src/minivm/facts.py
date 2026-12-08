"""Facts about registers that hold on ANY data with the schema.

origin(r)   (table, column) when every value of r is a value of that stored
            column: true after LOAD, and kept by GATHER and SLICE, which only
            pick existing values. Lets a rule use the column's constraints
            (not_null, check, key).
space(r)    an id such that two registers with the same id always have the
            same length: LOAD of the same table, GATHER through the same index,
            element-wise results with their operands, IOTA/FILL with their
            argument, SORT positions with the rows they sort.

These are facts, not estimates, so correctness decisions may rely on them.
"""
from . import ir
from .deps import dests, sources
from .opcodes import ELEMENTWISE


class Facts:
    def __init__(self, prog, schema):
        self.schema = schema
        self.origin = {}
        self.space = {}
        for k, ins in enumerate(prog):
            self._step(k, ins)

    def _step(self, k, ins):
        op, a = ins.op, ins.args
        if op == "OUT":
            return
        srcs = sources(ins)
        if op == "LOAD":
            t, c = a[1].lower().split(".")
            self.origin[a[0]] = (t, c)
            self.space[a[0]] = ("table", t)
        elif op == "GATHER":
            if a[1] in self.origin:
                self.origin[a[0]] = self.origin[a[1]]
            # a GATHER result has its index's length
            self.space[a[0]] = self.space.get(a[2], ("gather", a[2]))
        elif op == "SLICE":
            if a[1] in self.origin:
                self.origin[a[0]] = self.origin[a[1]]
            self.space[a[0]] = ("slice", self.space.get(a[1], ("reg", a[1])), a[2])
        elif op in ELEMENTWISE or op in ("IOTA", "FILL"):
            base = srcs[0] if srcs else None
            self.space[a[0]] = self.space.get(base, ("reg", base)) if base else ("instr", k)
        elif op == "SORT":
            key = srcs[0]
            self.space[a[0]] = self.space.get(key, ("reg", key))
        else:
            for d in dests(ins):
                self.space[d] = ("instr", k)

    def same_space(self, x, y):
        return x in self.space and self.space.get(x) == self.space.get(y)

    def table(self, r):
        o = self.origin.get(r)
        if o is None or self.schema is None:
            return None, None
        try:
            return self.schema[o[0]], o[1]
        except KeyError:
            return None, None

    def not_null(self, r):
        """Every value of r is non-NULL on any data with the schema."""
        t, c = self.table(r)
        return t is not None and (c in t.not_null or c in t.key)

    def check(self, r):
        """(lo, hi) bounds every non-NULL value of r satisfies, or None."""
        t, c = self.table(r)
        if t is None or c not in t.check:
            return None
        return tuple(t.check[c]), t.columns.get(c)
