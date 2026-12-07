"""TOPK n becomes n-1 and SLICE n becomes n+1."""
import re
from _common import run


def mutate(text, schema):
    text = re.sub(r"^(\s*TOPK\s+\w+\s*,\s*)(\d+)",
                  lambda m: m.group(1) + str(max(0, int(m.group(2)) - 1)), text, flags=re.I | re.M)
    return re.sub(r"^(\s*SLICE\s+\w+\s*,\s*\w+\s*,\s*)(\d+)",
                  lambda m: m.group(1) + str(int(m.group(2)) + 1), text, flags=re.I | re.M)


run(mutate)
