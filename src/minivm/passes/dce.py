"""D1: dead-code elimination.

Keep only the instructions whose results reach OUT (deps.Graph.live). In SSA
form every register has one definition, so "unused" is exact: nothing that is
removed can affect OUT. Removing an instruction can only remove an error, and
when the original errors anything goes, so no instruction has to be kept for
its side effects.
"""
from ..deps import Graph


def run(prog, schema=None):
    live = Graph(prog).live()
    return [ins for k, ins in enumerate(prog) if k in live]
