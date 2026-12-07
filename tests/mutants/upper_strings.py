"""Upper-case a STR output: string comparison must be exact."""
from _common import run, wrap_out

run(lambda text, schema: wrap_out(text, schema, "UPPER {d}, {s}", "STR"))
