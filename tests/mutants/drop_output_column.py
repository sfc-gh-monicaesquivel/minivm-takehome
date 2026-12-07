"""Drop the last OUT column."""
from _common import run, out_line, join


def mutate(text, schema):
    lines, k, cols = out_line(text)
    if k is not None and len(cols) > 1:
        lines[k] = "OUT " + ", ".join(cols[:-1])
    return join(lines)


run(mutate)
