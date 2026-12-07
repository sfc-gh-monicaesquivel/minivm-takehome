"""CONTROL (must pass): scale a NUM output by 1.0000001, within the 1e-6 tolerance."""
from _common import run, wrap_out

run(lambda text, schema: wrap_out(text, schema, "MUL {d}, {s}, 1.0000001", "NUM"))
