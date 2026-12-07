"""Skip the sort: SORT d, k ASC NF, ... becomes IOTA d, k."""
from _common import run, sub_first

run(lambda text, schema: sub_first(text, r"^(\s*)SORT(\s+\w+\s*,\s*)(\w+)[^;\n]*", r"\1IOTA\2\3"))
