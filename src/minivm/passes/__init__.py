"""Rewrite passes, in pipeline order. Each pass: (prog, schema) -> prog.

Every pass takes and returns a program in SSA form (each register set once).
Passes that loop check out_of_time() so one pass can't use up the 1 s limit.
"""
import time

DEADLINE = [None]          # set by the optimizer driver


def out_of_time():
    return DEADLINE[0] is not None and time.monotonic() > DEADLINE[0]


from . import cse, dce, gather_fold, sink  # noqa: E402

PIPELINE = [
    ("cse", cse.run),
    ("gather_fold", gather_fold.run),
    ("dce", dce.run),
    ("sink", sink.run),
    ("cse2", cse.run),          # sinking creates gathers that other columns already have
    ("dce2", dce.run),
]
