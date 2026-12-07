"""NULLs are no longer replaced: NVL d, a, b becomes NVL d, a, a."""
from _common import run, sub_all

run(lambda text, schema: sub_all(text, r"^(\s*NVL\s+\w+\s*,\s*)(\w+)\s*,\s*[^;\n]+", r"\1\2, \2"))
