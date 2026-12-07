"""Per-program results table, shared by ./evaluate and scripts/bench.py.

Columns:
  program        corpus program
  test           PASS, FAIL (with the tier or check that failed), "stopped" when
                 a defect in another program ended the run first, "partial" when
                 the time budget ran out before every tier, or "not checked"
  runs           (program, dataset) pairs compared; skips are pairs where the
                 original errored ("anything goes")
  cycles         original and optimized cycles on the example data (shown for a
                 FAIL too, whenever both programs ran)
  run ms         wall-clock time of bin/minivm on the example data, median of 3,
                 for the original and the optimized program. On small tables this
                 is dominated by process start-up (~6 ms), so cycles are the
                 meaningful measure; run ms shows that nothing got slower in practice
  factor         original / optimized cycles (the assignment's measure)
  opt ms         time ./optimize took for this program
"""
import math
import os
import statistics
import subprocess
import time

TIMING_REPEATS = 3


def time_minivm(vm, program, data, repeats=TIMING_REPEATS):
    """Median wall-clock ms of `vm program data`, or None if it fails."""
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        r = subprocess.run([vm, program, data], capture_output=True)
        times.append((time.perf_counter() - t0) * 1000)
        if r.returncode != 0:
            return None
    return statistics.median(times)


class Row:
    def __init__(self, name):
        self.name = name
        self.status = "not checked"
        self.detail = ""
        self.runs = 0
        self.skips = 0
        self.orig_cycles = None
        self.opt_cycles = None
        self.orig_ms = None
        self.opt_ms = None
        self.optimizer_ms = None

    def fail(self, detail):
        self.status = "FAIL"
        self.detail = detail

    @property
    def factor(self):
        if self.orig_cycles and self.opt_cycles:
            return self.orig_cycles / self.opt_cycles
        return None


def _fmt(v, spec=""):
    if v is None:
        return "-"
    return format(v, spec) if spec else str(v)


def render(rows, title=None):
    """Aligned plain-text table plus a summary line."""
    head = ["program", "test", "runs", "orig cycles", "opt cycles", "orig run ms",
            "opt run ms", "factor", "opt ms"]
    body = []
    for r in rows:
        test = r.status if not r.detail else f"{r.status} ({r.detail})"
        runs = str(r.runs) + (f" +{r.skips} skip" if r.skips else "")
        body.append([os.path.basename(r.name).replace(".mini", ""), test, runs,
                     _fmt(r.orig_cycles), _fmt(r.opt_cycles),
                     _fmt(r.orig_ms, ".1f"), _fmt(r.opt_ms, ".1f"),
                     "-" if r.factor is None else f"{r.factor:.2f}x",
                     _fmt(r.optimizer_ms, ".0f")])
    widths = [max(len(h), *(len(b[k]) for b in body)) if body else len(h)
              for k, h in enumerate(head)]
    left = {0, 1}
    line = lambda cells: "  ".join(c.ljust(widths[k]) if k in left else c.rjust(widths[k])
                                   for k, c in enumerate(cells))
    out = []
    if title:
        out.append(title)
    out.append(line(head))
    out.append("  ".join("-" * w for w in widths))
    out.extend(line(b) for b in body)
    factors = [r.factor for r in rows if r.factor]
    counts = {}
    for r in rows:
        counts[r.status] = counts.get(r.status, 0) + 1
    order = ["PASS", "FAIL", "stopped", "partial", "not checked"]
    summary = ", ".join(f"{counts[s]} {s}" for s in order if s in counts)
    if factors:
        gm = math.exp(sum(math.log(f) for f in factors) / len(factors))
        summary += (f"; cycles factor geometric mean {gm:.2f}x, "
                    f"min {min(factors):.2f}x, max {max(factors):.2f}x")
        o = [r.orig_ms for r in rows if r.orig_ms is not None and r.opt_ms is not None]
        n = [r.opt_ms for r in rows if r.orig_ms is not None and r.opt_ms is not None]
        if o:
            summary += f"; run time {sum(o):.0f} ms -> {sum(n):.0f} ms total"
    out.append(summary)
    return "\n".join(out)
