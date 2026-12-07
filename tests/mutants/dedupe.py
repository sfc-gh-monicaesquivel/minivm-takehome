"""Remove duplicate output rows (DISTINCT), which changes how often rows appear."""
from _common import run, out_line, join


def mutate(text, schema):
    lines, k, cols = out_line(text)
    if k is None:
        return text
    new = [f"GROUP __g, {', '.join(cols)}", "GFIRST __f, __g"]
    new += [f"GATHER __d{j}, {c}, __f" for j, c in enumerate(cols)]
    lines[k:k + 1] = new + ["OUT " + ", ".join(f"__d{j}" for j in range(len(cols)))]
    return join(lines)


run(mutate)
