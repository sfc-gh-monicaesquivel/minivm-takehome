"""Deliberately broken optimizers used to test ./evaluate.

Usage: python3 mutate.py MUTANT program.mini schema.json
Each mutant prints a subtly (or blatantly) wrong rewrite of the program.
"""
import re
import sys
import time

MUTANTS = {}


def mutant(fn):
    MUTANTS[fn.__name__] = fn
    return fn


def _lines(text):
    return text.splitlines()


def _sub_first(text, pattern, repl, flags=re.I | re.M):
    return re.sub(pattern, repl, text, count=1, flags=flags)


@mutant
def drop_filter(text):
    """Keep every row: IDX d, m  ->  IOTA d, m."""
    return _sub_first(text, r"^(\s*)IDX(\s)", r"\1IOTA\2")


@mutant
def drop_sort(text):
    """Skip the sort: SORT d, k ASC NF, ...  ->  IOTA d, k."""
    return _sub_first(text, r"^(\s*)SORT(\s+\w+\s*,\s*)(\w+)[^;\n]*", r"\1IOTA\2\3")


@mutant
def gt_to_ge(text):
    return re.sub(r"^(\s*)(GT|LT)(\s)", lambda m: m.group(1) + {"GT": "GE", "LT": "LE"}[m.group(2).upper()] + m.group(3),
                  text, flags=re.I | re.M)


@mutant
def drop_nvl(text):
    """NVL d, a, b  ->  NVL d, a, a  (NULLs are no longer replaced)."""
    return re.sub(r"^(\s*NVL\s+\w+\s*,\s*)(\w+)\s*,\s*[^;\n]+", r"\1\2, \2", text, flags=re.I | re.M)


@mutant
def swap_join(text):
    """HJOIN li, ri, lk, rk -> HJOIN ri, li, rk, lk: same pairs, different order."""
    return re.sub(r"^(\s*)(HJOIN|NLJOIN)(\s+)(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)",
                  r"\1\2\3\5, \4, \7, \6", text, flags=re.I | re.M)


@mutant
def nulls_first(text):
    """Flip NULL placement in every sort key."""
    return re.sub(r"\b(ASC|DESC)\s+(NF|NL)\b",
                  lambda m: f"{m.group(1)} {'NL' if m.group(2).upper() == 'NF' else 'NF'}", text, flags=re.I)


@mutant
def is_to_eq(text):
    """IS (NULL-safe) -> EQ (NULL-propagating)."""
    return re.sub(r"^(\s*)IS(\s)", r"\1EQ\2", text, flags=re.I | re.M)


@mutant
def topk_off_by_one(text):
    text = re.sub(r"^(\s*TOPK\s+\w+\s*,\s*)(\d+)", lambda m: m.group(1) + str(max(0, int(m.group(2)) - 1)),
                  text, flags=re.I | re.M)
    return re.sub(r"^(\s*SLICE\s+\w+\s*,\s*\w+\s*,\s*)(\d+)", lambda m: m.group(1) + str(int(m.group(2)) + 1),
                  text, flags=re.I | re.M)


@mutant
def drop_last_filter(text):
    """Turn the last IDX into IOTA (filters applied late, e.g. sanity checks)."""
    lines = _lines(text)
    for k in range(len(lines) - 1, -1, -1):
        if re.match(r"^\s*IDX\s", lines[k], re.I):
            lines[k] = re.sub(r"IDX", "IOTA", lines[k], count=1, flags=re.I)
            break
    return "\n".join(lines) + "\n"


@mutant
def drop_output_column(text):
    lines = _lines(text)
    for k in range(len(lines) - 1, -1, -1):
        m = re.match(r"^(\s*OUT\s+)([^;]*)", lines[k], re.I)
        if m:
            cols = [c.strip() for c in m.group(2).split(",")]
            if len(cols) > 1:
                cols = cols[:-1]
            lines[k] = m.group(1) + ", ".join(cols)
            break
    return "\n".join(lines) + "\n"


@mutant
def inject_error(text):
    """Make the optimized program fail at run time."""
    return re.sub(r"^(\s*OUT\s+)", r"\1__undefined_register, ", text, flags=re.I | re.M)


@mutant
def garbage(text):
    return "this is not a MiniVM program\n"


@mutant
def empty(text):
    return ""


@mutant
def slow(text):
    time.sleep(2)
    return text


@mutant
def crash(text):
    sys.exit(3)


def main():
    if len(sys.argv) != 4:
        print("usage: mutate.py MUTANT program.mini schema.json", file=sys.stderr)
        sys.exit(2)
    name, prog, _schema = sys.argv[1:]
    with open(prog) as f:
        text = f.read()
    sys.stdout.write(MUTANTS[name](text))


if __name__ == "__main__":
    main()
