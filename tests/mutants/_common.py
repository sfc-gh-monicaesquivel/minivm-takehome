"""Shared helpers for the mutant scripts in this directory.

Every mutant is a short script:

    python3 tests/mutants/NAME.py [program.mini|-] [schema.json]

It reads the program from the file (or stdin when the file is omitted or '-')
and prints the mutated program. Called as `NAME.py program.mini schema.json`
it has the same interface as ./optimize, so ./evaluate can test it directly.

A script whose docstring starts with "CONTROL" is a correct rewrite:
./evaluate must NOT flag it. Every other script is a broken optimizer that
./evaluate must catch.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_SCHEMA = os.path.join(ROOT, "examples", "schema.json")


def run(mutate):
    """Read the program, call mutate(text, schema) and print the result."""
    args = sys.argv[1:]
    if args and args[0] != "-":
        with open(args[0]) as f:
            text = f.read()
    else:
        text = sys.stdin.read()
    schema = load_schema(args[1] if len(args) > 1 else DEFAULT_SCHEMA)
    sys.stdout.write(mutate(text, schema))


# ---- text helpers ------------------------------------------------------------

def lines_of(text):
    return text.splitlines()


def join(lines):
    return "\n".join(lines) + "\n"


def sub_first(text, pattern, repl):
    return re.sub(pattern, repl, text, count=1, flags=re.I | re.M)


def sub_all(text, pattern, repl):
    return re.sub(pattern, repl, text, flags=re.I | re.M)


def out_line(text):
    """(lines, index of the OUT line, OUT operands)."""
    lines = lines_of(text)
    for k in range(len(lines) - 1, -1, -1):
        m = re.match(r"^(\s*OUT\s+)([^;]*)", lines[k], re.I)
        if m:
            return lines, k, [c.strip() for c in m.group(2).split(",")]
    return lines, None, []


# ---- schema and simple type tracking ----------------------------------------

def load_schema(path):
    schema = {}
    if not path or not os.path.exists(path):
        return schema
    with open(path) as f:
        raw = json.load(f)
    for t, obj in raw.items():
        schema[t.lower()] = {
            "cols": {c["name"].lower(): c["type"].upper() for c in obj["columns"]},
            "not_null": {c.lower() for c in obj.get("not_null", []) + obj.get("key", [])},
            "check": {k.lower(): v for k, v in obj.get("check", {}).items()},
            "stats": {k.lower(): v for k, v in obj.get("stats", {}).get("columns", {}).items()},
        }
    return schema


_INSTR = re.compile(r"^[ \t]*(\w+)[ \t]+([^;\n]*)", re.M)


def provenance(text, schema):
    """register -> (table, column) and register -> type, for registers that are
    a stored column, possibly gathered or sliced."""
    prov, typ = {}, {}
    for m in _INSTR.finditer(text):
        op, args = m.group(1).upper(), [a.strip() for a in m.group(2).split(",")]
        if op == "LOAD" and len(args) == 2 and "." in args[1]:
            t, c = args[1].lower().split(".")
            prov[args[0]] = (t, c)
            typ[args[0]] = schema.get(t, {}).get("cols", {}).get(c)
        elif op in ("GATHER", "SLICE") and len(args) == 3:
            prov[args[0]] = prov.get(args[1])
            typ[args[0]] = typ.get(args[1])
        elif args and op != "OUT":
            prov.pop(args[0], None)
            typ.pop(args[0], None)
    return prov, typ


def wrap_out(text, schema, template, want):
    """Replace the first OUT column of type `want` by `template` applied to it."""
    _, typ = provenance(text, schema)
    lines, k, cols = out_line(text)
    if k is None:
        return text
    for j, c in enumerate(cols):
        if typ.get(c) == want:
            lines.insert(k, template.format(d="__m", s=c))
            cols[j] = "__m"
            lines[k + 1] = "OUT " + ", ".join(cols)
            break
    return join(lines)


_CMP = re.compile(r"^(\s*)(GT|GE|LT|LE)(\s+)(\w+)\s*,\s*(\w+)\s*,\s*(-?\d+(?:\.\d+)?)\s*(;.*)?$", re.I)


def holds(op, lit, lo, hi):
    """Whether `x OP lit` is true for every x in [lo, hi]."""
    if op in ("GT", "GE"):
        return lo is not None and (lo > lit if op == "GT" else lo >= lit)
    return hi is not None and (hi < lit if op == "LT" else hi <= lit)


def make_always_true(text, schema, decide):
    """Replace `CMP d, r, lit` with an always-TRUE `IS d, r, r` where
    decide(op, lit, table, column, schema_table) says so."""
    prov, _ = provenance(text, schema)
    out = []
    for line in lines_of(text):
        m = _CMP.match(line)
        if m:
            src = prov.get(m.group(5))
            if src and decide(m.group(2).upper(), float(m.group(6)), src[0], src[1],
                              schema.get(src[0], {})):
                line = f"{m.group(1)}IS{m.group(3)}{m.group(4)}, {m.group(5)}, {m.group(5)}"
        out.append(line)
    return join(out)
