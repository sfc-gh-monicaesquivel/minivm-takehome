"""Keep every row: the first IDX becomes IOTA."""
from _common import run, sub_first

run(lambda text, schema: sub_first(text, r"^(\s*)IDX(\s)", r"\1IOTA\2"))
