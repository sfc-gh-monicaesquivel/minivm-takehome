"""Add a division that fails only on data where orders.o_qty is 0."""
from _common import run, out_line, join


def mutate(text, schema):
    lines, k, _ = out_line(text)
    if k is not None:
        lines[k:k] = ["LOAD __q, orders.o_qty", "DIV __r, 1, __q"]
    return join(lines)


run(mutate)
