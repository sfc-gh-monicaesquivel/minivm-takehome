"""Remove the last filter (like dropping a "sanity check"): the last IDX becomes IOTA."""
import re
from _common import run, lines_of, join


def mutate(text, schema):
    lines = lines_of(text)
    for k in range(len(lines) - 1, -1, -1):
        if re.match(r"^\s*IDX\s", lines[k], re.I):
            lines[k] = re.sub(r"IDX", "IOTA", lines[k], count=1, flags=re.I)
            break
    return join(lines)


run(mutate)
