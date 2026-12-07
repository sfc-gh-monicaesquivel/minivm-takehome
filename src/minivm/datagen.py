"""Random table-set generator that satisfies a schema's constraints.

Honors key, not_null, refs (parents generated first, self-references
allowed), check bounds and sorted. Values are drawn from small pools so that
joins match, groups collide and ties are common, and are mixed with the
program's literals (and their neighbours) so filters sit on their boundaries.

bin/minivm checks every declared constraint when it loads a table set, so
anything we get wrong here is caught there (see tests/test_datagen.py).
"""
import datetime as dt
import random
import re
from decimal import Decimal
from typing import Dict, List, Optional

from .schema import Schema, Table

PROFILES = ["small", "empty", "single", "nulls", "dupes", "boundary", "wide"]


class Literals:
    """Literal values that appear in a program, grouped by type."""
    def __init__(self, text: str = ""):
        self.ints, self.nums, self.strs, self.dates = set(), set(), set(), set()
        for m in re.finditer(r"'((?:[^']|'')*)'", text):
            self.strs.add(m.group(1).replace("''", "'"))
        stripped = re.sub(r"'(?:[^']|'')*'", "", text)
        stripped = re.sub(r";[^\n]*", "", stripped)
        for m in re.finditer(r"#(\d{4}-\d{2}-\d{2})#", stripped):
            self.dates.add(m.group(1))
        stripped = re.sub(r"#\d{4}-\d{2}-\d{2}#", "", stripped)
        for m in re.finditer(r"(?<![\w.])-?\d+\.\d+(?![\w.])", stripped):
            self.nums.add(Decimal(m.group(0)))
        for m in re.finditer(r"(?<![\w.])-?\d+(?![\w.])", stripped):
            v = int(m.group(0))
            if abs(v) < 2**31:
                self.ints.add(v)


def _parse_date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def _sort_val(v, typ):
    if v is None:
        return (0,)
    if typ in ("INT", "NUM"):
        return (1, Decimal(str(v)))
    return (1, v)


class Generator:
    def __init__(self, schema: Schema, seed: int, profile: str, lits: Literals):
        self.s = schema
        self.rng = random.Random(seed)
        self.profile = profile
        self.lits = lits
        self.data: Dict[str, dict] = {}
        self.rows: Dict[str, List[list]] = {}

    # ---- value pools ---------------------------------------------------------

    def _bounds(self, t: Table, col: str):
        lo, hi = None, None
        if col in t.check:
            lo, hi = t.check[col]
        return lo, hi

    def _stats(self, t: Table, col: str) -> dict:
        cols = t.stats.get("columns", {}) if t.stats else {}
        for k, v in cols.items():
            if k.lower() == col:
                return v
        return {}

    def _in_bounds(self, v, lo, hi, typ) -> bool:
        if v is None or (lo is None and hi is None):
            return True
        if typ == "DATE":
            return (lo is None or v >= lo) and (hi is None or v <= hi)
        d = Decimal(str(v))
        return (lo is None or d >= Decimal(str(lo))) and (hi is None or d <= Decimal(str(hi)))

    def value(self, t: Table, col: str):
        typ = t.columns[col]
        st = self._stats(t, col)
        lo, hi = self._bounds(t, col)
        r = self.rng
        for _ in range(20):
            v = self._raw_value(typ, st, lo, hi)
            if self._in_bounds(v, lo, hi, typ):
                return v
        # fall back to a bound itself
        b = lo if lo is not None else hi
        if typ == "INT":
            return int(Decimal(str(b)))
        if typ == "NUM":
            return str(b)
        return b

    def _raw_value(self, typ, st, lo, hi):
        r = self.rng
        boundary = self.profile == "boundary" or r.random() < 0.25
        if typ == "INT":
            pool = [0, 1, 2, 3, 5, 10, -1]
            pool += [int(c[0]) for c in st.get("common", []) if isinstance(c[0], int)]
            if st.get("min") is not None and isinstance(st.get("min"), int):
                pool += [st["min"], st["max"]]
            if lo is not None:
                pool += [int(Decimal(str(lo))), int(Decimal(str(lo))) + 1]
            if hi is not None:
                pool += [int(Decimal(str(hi))), int(Decimal(str(hi))) - 1]
            if boundary and self.lits.ints:
                L = r.choice(sorted(self.lits.ints))
                return L + r.choice([-1, 0, 0, 1])
            if self.profile == "wide":
                return r.randint(-1000, 100000)
            return r.choice(pool) if r.random() < 0.6 else r.randint(0, 40)
        if typ == "NUM":
            if boundary and (self.lits.nums or self.lits.ints):
                cands = [Decimal(x) for x in self.lits.nums] + [Decimal(x) for x in self.lits.ints]
                L = r.choice(cands)
                v = L + r.choice([Decimal("-0.01"), Decimal(0), Decimal(0), Decimal("0.01"), Decimal(1), Decimal(-1)])
            elif lo is not None and r.random() < 0.3:
                v = Decimal(str(lo)) + r.choice([Decimal(0), Decimal("0.01")])
            elif hi is not None and r.random() < 0.3:
                v = Decimal(str(hi)) - r.choice([Decimal(0), Decimal("0.01")])
            else:
                base = r.choice([0, 1, 5, 10, 99, 100, 250, 500, 750, 1000, 2500])
                v = Decimal(base) + Decimal(r.randint(0, 99)) / 100
                if r.random() < 0.2:
                    v = -v
            s = str(v)
            if r.random() < 0.2 and "." in s:
                s = s + "0"            # different scale, same value
            elif r.random() < 0.1 and "." not in s:
                s = s + ".0"
            return s
        if typ == "STR":
            pool = ["", " ", "a", "A", "ab", "ab ", " ab", "AB", "x", "open", "closed",
                    "shipped", "Open", "it's", "Garden", "Tent 2"]
            pool += [str(c[0]) for c in st.get("common", []) if isinstance(c[0], str)]
            lits = sorted(self.lits.strs)
            if lits and (boundary or r.random() < 0.3):
                L = r.choice(lits)
                return r.choice([L, L, L.upper(), L.lower(), L + " ", " " + L, L[:-1] if L else "z", L + "x"])
            if self.profile == "wide" and r.random() < 0.3:
                return "".join(r.choice("abcXYZ %_") for _ in range(r.randint(0, 60)))
            return r.choice(pool)
        if typ == "DATE":
            cands = ["2023-12-31", "2024-01-01", "2024-01-31", "2024-02-28", "2024-02-29",
                     "2024-03-01", "2024-06-15", "2024-12-31", "2025-01-01", "2000-01-01"]
            if st.get("min"):
                cands += [st["min"], st["max"]]
            if self.lits.dates and (boundary or r.random() < 0.3):
                d = _parse_date(r.choice(sorted(self.lits.dates)))
                d += dt.timedelta(days=r.choice([-1, 0, 0, 1]))
                return d.isoformat()
            # YEAR/MONTH/DAY filters compare with INT literals: build dates on them
            years = [y for y in self.lits.ints if 1900 <= y <= 2100]
            if years and (boundary or r.random() < 0.5):
                months = [m for m in self.lits.ints if 1 <= m <= 12] or list(range(1, 13))
                y = r.choice(years) + r.choice([0, 0, 0, -1, 1])
                m = r.choice(months) if r.random() < 0.7 else r.randint(1, 12)
                last = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).day
                day = r.choice([1, 1, last, last, r.randint(1, last)])
                return dt.date(y, m, day).isoformat()
            d = _parse_date(r.choice(cands))
            if r.random() < 0.5:
                d += dt.timedelta(days=r.randint(-40, 40))
            return d.isoformat()
        raise ValueError(typ)

    # ---- tables ----------------------------------------------------------------

    def _order(self) -> List[str]:
        """Parents before children (refs), self-references ignored."""
        names = list(self.s.tables)
        deps = {n: set() for n in names}
        for n in names:
            for target in self.s.tables[n].refs.values():
                p = target.split(".")[0].lower()
                if p != n and p in deps:
                    deps[n].add(p)
        order, seen = [], set()

        def visit(n, stack=()):
            if n in seen:
                return
            if n in stack:
                return  # cycle: generate in any order (refs fixed up later)
            for p in deps[n]:
                visit(p, stack + (n,))
            seen.add(n)
            order.append(n)
        for n in names:
            visit(n)
        return order

    def _nrows(self, t: Table) -> int:
        r = self.rng
        p = self.profile
        if p == "empty":
            return 0 if r.random() < 0.6 else r.randint(0, 3)
        if p == "single":
            return r.choice([0, 1, 1, 2])
        if p == "wide":
            return r.randint(20, 120)
        return r.randint(0, 12) if r.random() < 0.8 else r.randint(12, 40)

    def table(self, name: str):
        t = self.s.tables[name]
        n = self._nrows(t)
        null_rate = {"nulls": 0.4, "dupes": 0.05}.get(self.profile, 0.12)
        rows = []
        keyset = set()
        attempts = 0
        while len(rows) < n and attempts < n * 30:
            attempts += 1
            row = []
            for c in t.col_names:
                nullable = c not in t.not_null and c not in t.key
                if nullable and self.rng.random() < null_rate:
                    row.append(None)
                    continue
                if c in t.refs:
                    v = self._ref_value(t, c, rows)
                    if v is _MISSING:
                        row = None
                        break
                    row.append(v)
                    continue
                if self.profile == "dupes" and rows and self.rng.random() < 0.5 and c not in t.key:
                    row.append(self.rng.choice(rows)[t.col_names.index(c)])
                    continue
                row.append(self.value(t, c))
            if row is None:
                continue
            if t.key:
                kv = tuple(_sort_val(row[t.col_names.index(k)], t.columns[k]) for k in t.key)
                if kv in keyset:
                    continue
                keyset.add(kv)
            rows.append(row)
        if t.sorted:
            idx = [t.col_names.index(c) for c in t.sorted]
            rows.sort(key=lambda r: [_sort_val(r[i], t.columns[t.col_names[i]]) for i in idx])
        self.rows[name] = rows

    def _ref_value(self, t: Table, col: str, own_rows):
        tname, tcol = t.refs[col].split(".")
        tname, tcol = tname.lower(), tcol.lower()
        nullable = col not in t.not_null and col not in t.key
        if tname == t.name.lower():
            parent_rows = own_rows
        else:
            parent_rows = self.rows.get(tname, [])
        parent = self.s.tables[tname]
        if not parent_rows:
            if tname == t.name.lower() and not nullable:
                return _MISSING
            return None if nullable else _MISSING
        v = self.rng.choice(parent_rows)[parent.col_names.index(tcol)]
        # INT and NUM may refer to each other
        if t.columns[col] == "INT" and isinstance(v, str):
            d = Decimal(v)
            if d != d.to_integral_value():
                return _MISSING
            v = int(d)
        elif t.columns[col] == "NUM" and isinstance(v, int):
            v = str(v)
        if col in t.check and not self._in_bounds(v, *self._bounds(t, col), t.columns[col]):
            return None if nullable else _MISSING
        return v

    def generate(self) -> dict:
        for name in self._order():
            self.table(name)
        out = {}
        for name, t in self.s.tables.items():
            obj = {"columns": [{"name": c, "type": t.columns[c]} for c in t.col_names]}
            if t.key:
                obj["key"] = t.key
            if t.not_null:
                obj["not_null"] = t.not_null
            if t.refs:
                obj["refs"] = t.refs
            if t.check:
                obj["check"] = t.check
            if t.sorted:
                obj["sorted"] = t.sorted
            obj["rows"] = self.rows[name]
            out[t.name] = obj
        return out


class _Missing:
    pass


_MISSING = _Missing()


def generate(schema: Schema, seed: int, profile: str, program_text: str = "") -> dict:
    return Generator(schema, seed, profile, Literals(program_text)).generate()
