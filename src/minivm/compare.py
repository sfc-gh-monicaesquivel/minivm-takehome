"""Result comparison under the task's rules.

- Same number of columns.
- Numbers agree within 1e-6 relative (INT may be printed as a string of digits,
  NUM is a string that keeps its scale, so '1.0' == '1.00' == 1).
- NULL equals only NULL; BOOL equals only BOOL.
- Row order is ignored (multiset compare) unless the original program
  specifies it, in which case rows must appear in the original's rank order;
  rows tied on the sort keys may appear in any order among themselves. If the
  ordered output was truncated by TOPK/SLICE, the last tie group may be any
  equally sized subset of the tied rows (SQL `ORDER BY ... LIMIT` semantics).
"""
import re
from decimal import Decimal, InvalidOperation
from typing import List, Optional

REL_TOL = Decimal("1e-6")
_NUMERIC = re.compile(r"^-?\d+(\.\d*)?$|^-?\.\d+$")


def _num(v) -> Optional[Decimal]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, int):
        return Decimal(v)
    if isinstance(v, float):
        return Decimal(repr(v))
    if isinstance(v, str) and _NUMERIC.match(v):
        try:
            return Decimal(v)
        except InvalidOperation:
            return None
    return None


def values_equal(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        if na == nb:
            return True
        return abs(na - nb) <= REL_TOL * max(abs(na), abs(nb))
    return a == b


def rows_equal(r1, r2) -> bool:
    return len(r1) == len(r2) and all(values_equal(x, y) for x, y in zip(r1, r2))


def _canon(v):
    """Sort key that puts approximately equal values next to each other."""
    if v is None:
        return (0, 0)
    if isinstance(v, bool):
        return (1, int(v))
    n = _num(v)
    if n is not None:
        return (2, float(n))
    return (3, str(v))


def multiset_diff(a: List[list], b: List[list]) -> Optional[str]:
    if len(a) != len(b):
        return f"row count differs: expected {len(a)}, got {len(b)}"
    sa = sorted(a, key=lambda r: [_canon(v) for v in r])
    sb = sorted(b, key=lambda r: [_canon(v) for v in r])
    if all(rows_equal(x, y) for x, y in zip(sa, sb)):
        return None
    # Fallback for values that are equal within tolerance but sort apart.
    if len(a) <= 3000:
        remaining = list(sb)
        for row in sa:
            for k, cand in enumerate(remaining):
                if rows_equal(row, cand):
                    remaining.pop(k)
                    break
            else:
                return f"expected row not found: {row}"
        return None
    for x, y in zip(sa, sb):
        if not rows_equal(x, y):
            return f"rows differ: expected {x}, got {y}"
    return None


def ordered_diff(orig_rows: List[list], ranks: List[int], opt_rows: List[list],
                 cut: bool) -> Optional[str]:
    """Compare rows in rank order; tie groups compare as multisets."""
    if len(orig_rows) != len(opt_rows):
        return f"row count differs: expected {len(orig_rows)}, got {len(opt_rows)}"
    start = 0
    n = len(orig_rows)
    while start < n:
        end = start
        while end < n and ranks[end] == ranks[start]:
            end += 1
        exp, got = orig_rows[start:end], opt_rows[start:end]
        last = end == n
        if cut and last:
            # Which tied rows survive the cut is unspecified, but the values the
            # tied rows share (typically the sort keys) are not.
            for j in range(len(exp[0])):
                if all(values_equal(r[j], exp[0][j]) for r in exp):
                    for r in got:
                        if not values_equal(r[j], exp[0][j]):
                            return (f"ordered rows {start}..{end - 1} (tied at the cut) differ "
                                    f"in column {j}: expected {exp[0][j]!r}, got {r[j]!r}")
        else:
            d = multiset_diff(exp, got)
            if d:
                return f"ordered rows {start}..{end - 1} differ: {d}"
        start = end
    return None


def compare(orig: dict, opt: dict, ordered: bool, cut: bool, ncols: int,
            ranks: Optional[List[int]] = None) -> Optional[str]:
    """Return None if equivalent, else a short description of the difference."""
    if opt.get("ncols") != ncols:
        return f"ncols differs: expected {ncols}, got {opt.get('ncols')}"
    orig_rows = [r[:ncols] for r in orig["rows"]]
    opt_rows = opt["rows"]
    if ordered and ranks is not None and _non_decreasing(ranks):
        return ordered_diff(orig_rows, ranks, opt_rows, cut)
    return multiset_diff(orig_rows, opt_rows)


def _non_decreasing(xs) -> bool:
    return all(int(xs[k]) <= int(xs[k + 1]) for k in range(len(xs) - 1))
