"""NULL-safe IS becomes NULL-propagating EQ."""
from _common import run, sub_all

run(lambda text, schema: sub_all(text, r"^(\s*)IS(\s)", r"\1EQ\2"))
