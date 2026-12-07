"""CONTROL (must pass): 250.00 becomes 250.000, the same value printed at a different scale."""
from _common import run, wrap_out

run(lambda text, schema: wrap_out(text, schema, "ADD {d}, {s}, 0.000", "NUM"))
