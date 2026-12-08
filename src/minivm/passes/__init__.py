"""Rewrite passes, in pipeline order. Each pass: (prog, schema) -> prog.

Every pass takes and returns a program in SSA form (each register set once).
Passes that loop check out_of_time() so one pass can't use up the 1 s limit.
"""
import time

DEADLINE = [None]          # set by the optimizer driver


def out_of_time():
    return DEADLINE[0] is not None and time.monotonic() > DEADLINE[0]


from . import (constraints, cse, dce, filter_sort, gather_fold, join_choice,  # noqa: E402
               selfjoin_agg, sink, sort_elim)

PIPELINE = [
    ("cse", cse.run),
    ("constraints", constraints.run),
    ("dce0", dce.run),
    ("selfjoin_agg", selfjoin_agg.run),
    ("filter_sort", filter_sort.run),
    ("sort_elim", sort_elim.run),
    ("constraints2", constraints.run),   # GATHER through the new IOTA is the column itself
    ("gather_fold", gather_fold.run),
    ("dce", dce.run),
    ("sink", sink.run),
    ("cse2", cse.run),          # sinking creates gathers that other columns already have
    ("dce2", dce.run),
    ("join_choice", join_choice.run),   # last: sizes are best known once filters have moved
]
