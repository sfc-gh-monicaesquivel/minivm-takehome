"""Scale a NUM output by 1.00001: a 1e-5 relative error, beyond the 1e-6 tolerance."""
from _common import run, wrap_out

run(lambda text, schema: wrap_out(text, schema, "MUL {d}, {s}, 1.00001", "NUM"))
