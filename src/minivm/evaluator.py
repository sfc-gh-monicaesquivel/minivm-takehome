"""./evaluate OPTIMIZER: look for defects in an optimizer.

Checks run in tiers, cheapest first, and the run stops at the first tier that
finds a defect (unless --keep-going):

  tier 0  optimizer: run `OPTIMIZER program.mini schema.json` once per program,
          shortest programs first (the optimizer only sees the schema, so its
          output is the same for any data). A crash, a non-zero exit, no output,
          or more than 1 second is a defect. On the first defect, still-running
          optimizer processes are killed.
  tier 1  static: the optimized text must parse, end with its only OUT, have as
          many OUT columns as the original, and read only registers it has set.
          Confirmed with one minivm run before it is reported.
  tier 2+ data: original vs optimized through bin/minivm, one dataset kind per
          tier, cheapest first: real, empty, single, small, nulls, dupes,
          boundary, wide (generated data satisfies the schema).
            - original errors                    -> skip (anything goes)
            - optimized errors                   -> defect
            - results differ (compare.py rules)  -> defect

Within a tier, checks run in parallel; a tier finishes before the next starts.

Exit status: 0 if no defect was found, 1 if any was, 2 on usage errors.
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import compare, datagen, ir, order, report
from .schema import Schema

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MINIVM = os.path.join(ROOT, "bin", "minivm")
OPT_TIME_LIMIT = 1.0


def _direct_binary():
    """The platform build bin/minivm would exec; skipping the wrapper saves ~25 ms a run."""
    import platform
    osname = platform.system().lower()
    arch = platform.machine().lower()
    osname = {"darwin": "macos"}.get(osname, osname)
    ext = ""
    if osname.startswith(("windows", "mingw", "msys", "cygwin")):
        osname, ext = "windows", ".exe"
    arch = {"arm64": "aarch64", "amd64": "x86_64"}.get(arch, arch)
    path = os.path.join(ROOT, "bin", f"minivm-{osname}-{arch}{ext}")
    if os.access(path, os.X_OK):
        if osname == "macos":
            subprocess.run(["xattr", "-d", "com.apple.quarantine", path],
                           capture_output=True)
        return path
    return MINIVM


VM = None


class Defect(Exception):
    pass


def run_minivm(program_path, data_path, timeout=30):
    r = subprocess.run([VM or MINIVM, program_path, data_path], capture_output=True,
                       text=True, timeout=timeout)
    if r.returncode != 0:
        return None, r.stderr.strip()
    return json.loads(r.stdout), None


class Stopped(Exception):
    """The run is stopping (a defect was found elsewhere); result unknown."""


def _kill(p):
    """Kill an optimizer and anything it started; it may already be gone."""
    try:
        os.killpg(p.pid, 9)
    except OSError:
        try:
            p.kill()
        except OSError:
            pass


class Procs:
    """Running optimizer processes, so they can be killed when the run stops."""
    def __init__(self):
        self.lock = threading.Lock()
        self.live = set()
        self.stopping = False

    def start(self, cmd):
        with self.lock:
            if self.stopping:
                raise Stopped()
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True, start_new_session=True)
            self.live.add(p)
            return p

    def done(self, p):
        with self.lock:
            self.live.discard(p)

    def kill_all(self):
        with self.lock:
            self.stopping = True
            for p in self.live:
                _kill(p)


def run_optimizer(optimizer, program, schema, procs, timeout=OPT_TIME_LIMIT):
    """Return (stdout, elapsed) or raise Defect / Stopped."""
    best = None
    hard = max(3 * timeout, 3)
    for attempt in range(2):          # one retry to absorb scheduler noise
        t0 = time.monotonic()
        try:
            p = procs.start([optimizer, program, schema])
        except OSError as e:
            raise Defect(f"optimizer could not be run: {e}")
        try:
            out, err = p.communicate(timeout=hard)
        except subprocess.TimeoutExpired:
            _kill(p)
            p.communicate()
            raise Defect(f"optimizer did not finish within {hard:.0f}s")
        finally:
            procs.done(p)
        elapsed = time.monotonic() - t0
        if procs.stopping:
            raise Stopped()
        if p.returncode != 0:
            raise Defect(f"optimizer exited {p.returncode}: {err.strip()[:500]}")
        if not out.strip():
            raise Defect("optimizer printed no program")
        best = (out, elapsed)
        if elapsed <= timeout:
            return best
    raise Defect(f"optimizer took {best[1]:.2f}s (limit {timeout:.0f}s)")


from .validate import static_problems  # noqa: E402  (shared with the optimizer)


# Dataset kinds, cheapest first: one data tier each.
DATA_TIERS = ["real", "empty", "single", "small", "nulls", "dupes", "boundary", "wide"]
assert sorted(DATA_TIERS[1:]) == sorted(datagen.PROFILES)


class Case:
    def __init__(self, name, program, schema, data):
        self.name, self.program, self.schema, self.data = name, program, schema, data


def program_files(paths):
    """.mini files from a list of directories and/or single .mini files."""
    out = []
    for d in paths:
        if os.path.isfile(d):
            out.append(d)
        else:
            out.extend(sorted(glob.glob(os.path.join(d, "*.mini"))))
    return out


def corpus(args):
    """All programs, shortest first (cheapest to optimize and to run)."""
    cases = []
    for p in program_files(args.programs):
        base = p[:-5]
        schema = base + ".schema.json" if os.path.exists(base + ".schema.json") else args.schema
        data = base + ".data.json" if os.path.exists(base + ".data.json") else args.data
        cases.append(Case(os.path.relpath(p, ROOT), p, schema, data))
    cases.sort(key=lambda c: (os.path.getsize(c.program), c.name))
    return cases


class Evaluator:
    def __init__(self, optimizer, args):
        self.optimizer = optimizer
        self.args = args
        self.tmp = tempfile.mkdtemp(prefix="minivm-eval-")
        self.deadline = time.monotonic() + args.budget
        self.defects = []
        self.lock = threading.Lock()
        self.stats = {"checked": 0, "skipped": 0, "instr_fallback": 0}
        self.cycles = []
        self.rows = {}                       # program name -> report.Row
        self.procs = Procs()
        self.tier = "optimizer"
        self.tiers_run = []

    def log(self, msg):
        if self.args.verbose:
            print(msg, file=sys.stderr, flush=True)

    def defect(self, case, msg, data_path=None, opt_path=None):
        with self.lock:
            self.defects.append((case.name, f"[tier {self.tier}] {msg}", data_path, opt_path))
            row = self.rows.get(case.name)
            if row is not None and row.status != "FAIL":
                row.fail(self.tier)

    def stop_requested(self):
        return bool(self.defects) and not self.args.keep_going

    # -- per program ------------------------------------------------------------

    def prepare(self, case):
        """Optimize once and instrument the original. Returns a job context."""
        with open(case.program) as f:
            text = f.read()
        if self.stop_requested():
            return None
        try:
            opt_text, elapsed = run_optimizer(self.optimizer, case.program, case.schema, self.procs)
        except Stopped:
            return None
        except Defect as e:
            self.defect(case, str(e))
            if self.stop_requested():
                self.procs.kill_all()
            return None
        safe = case.name.replace(os.sep, "_")
        opt_path = os.path.join(self.tmp, safe + ".opt.mini")
        with open(opt_path, "w") as f:
            f.write(opt_text)
        inst_path = None
        info = None
        try:
            info = order.instrument(text)
            inst_path = os.path.join(self.tmp, safe + ".inst.mini")
            with open(inst_path, "w") as f:
                f.write(info.program)
        except Exception as e:                       # unparsable: compare unordered
            self.log(f"{case.name}: order analysis failed ({e}); comparing as multiset")
        self.log(f"{case.name}: optimized in {elapsed:.2f}s; "
                 f"order {'specified' if info and info.ordered else 'free'}")
        self.rows[case.name].optimizer_ms = elapsed * 1000
        return {"case": case, "text": text, "opt": opt_path, "opt_text": opt_text,
                "inst": inst_path, "info": info}

    def static_check(self, ctx):
        """Tier 1: problems visible in the optimized text, confirmed with one minivm run."""
        if self.stop_requested():
            return
        case, info = ctx["case"], ctx["info"]
        problems = static_problems(ctx["opt_text"], info.ncols if info else None)
        if not problems:
            return
        # Our parser is not minivm: only report what minivm confirms on the real data
        # (and only if the original itself runs there, else anything goes).
        orig, _ = run_minivm(case.program, case.data)
        if orig is None:
            return
        opt, err = run_minivm(ctx["opt"], case.data)
        if opt is None or opt.get("ncols") != orig.get("ncols"):
            detail = err or f"ncols {opt.get('ncols')} vs {orig.get('ncols')}"
            self.defect(case, f"optimized program is invalid: {'; '.join(problems)} "
                              f"(minivm: {detail})", case.data, ctx["opt"])
        else:
            self.log(f"{case.name}: static check said {problems} but minivm runs it; ignored")

    def datasets(self, ctx, kind):
        """Dataset specs for one tier: ('real', None) or (profile, seed)."""
        if kind == "real":
            return [("real", None)]
        return [(kind, self.args.seed + s) for s in range(self.args.seeds)]

    def materialize(self, ctx, prof, seed):
        case = ctx["case"]
        if prof == "real":
            return case.data, "real"
        if "schema_obj" not in ctx:
            ctx["schema_obj"] = Schema(case.schema)
        tables = datagen.generate(ctx["schema_obj"], seed, prof, ctx["text"])
        safe = case.name.replace(os.sep, "_")
        path = os.path.join(self.tmp, f"{safe}.{prof}.{seed}.json")
        with open(path, "w") as f:
            json.dump(tables, f)
        return path, f"{prof}/seed={seed}"

    def check(self, ctx, prof, seed):
        if self.stop_requested():
            return
        if time.monotonic() > self.deadline:
            return
        data_path, label = self.materialize(ctx, prof, seed)
        case, info = ctx["case"], ctx["info"]
        orig, ranks, ordered, cut = None, None, False, False
        if ctx["inst"]:
            res, _ = run_minivm(ctx["inst"], data_path)
            if res is not None:
                orig = res
                ncols = info.ncols
                if info.ordered:
                    ranks = [r[ncols] for r in res["rows"]]
                    ordered, cut = True, info.cut
        if orig is None:
            res, err = run_minivm(case.program, data_path)
            if res is None:
                with self.lock:
                    self.stats["skipped"] += 1
                    self.rows[case.name].skips += 1
                return                                   # original errors: anything goes
            if ctx["inst"]:
                with self.lock:
                    self.stats["instr_fallback"] += 1
            orig = res
        ncols = info.ncols if info else orig["ncols"]
        opt, err = run_minivm(ctx["opt"], data_path)
        with self.lock:
            self.stats["checked"] += 1
            self.rows[case.name].runs += 1
        if opt is None:
            self.defect(case, f"optimized program errors on {label}: {err}", data_path, ctx["opt"])
            return
        if label == "real":                          # recorded even if the results differ
            plain, _ = run_minivm(case.program, data_path)
            with self.lock:
                row = self.rows[case.name]
                row.orig_cycles = plain and plain.get("cycles")
                row.opt_cycles = opt.get("cycles")
                ctx["timing"] = (case.program, ctx["opt"], data_path)
        diff = compare.compare(orig, opt, ordered, cut, ncols, ranks)
        if diff:
            kind = "ordered" if ordered else "unordered"
            self.defect(case, f"results differ on {label} ({kind}): {diff}", data_path, ctx["opt"])
            return
        with self.lock:
            self.stats["nonempty"] = self.stats.get("nonempty", 0) + bool(orig["rows"])

    # -- driver -------------------------------------------------------------------

    def _tier(self, pool, name, fn, jobs):
        """Run one tier's jobs in parallel; stop early on a defect."""
        self.tier = name
        self.tiers_run.append(name)
        futures = [pool.submit(fn, *j) for j in jobs]
        results = []
        for f in as_completed(futures):
            if f.cancelled():
                continue
            results.append(f.result())
            if self.stop_requested():
                for g in futures:
                    g.cancel()               # queued checks never start
        return results

    def run(self, cases):
        for c in cases:
            self.rows[c.name] = report.Row(c.name)
        workers = self.args.jobs or max(2, os.cpu_count() or 2)
        completed = False
        with ThreadPoolExecutor(workers) as pool:
            ctxs = [c for c in self._tier(pool, "optimizer", self.prepare, [(c,) for c in cases]) if c]
            ctxs.sort(key=lambda c: (os.path.getsize(c["case"].program), c["case"].name))
            if not self.stop_requested():
                self._tier(pool, "static", self.static_check, [(c,) for c in ctxs])
            for kind in DATA_TIERS:
                if self.stop_requested() or time.monotonic() > self.deadline:
                    break
                jobs = [(ctx, prof, seed) for ctx in ctxs for prof, seed in self.datasets(ctx, kind)]
                self._tier(pool, f"data:{kind}", self.check, jobs)
            else:
                completed = not self.stop_requested() and time.monotonic() <= self.deadline
        for row in self.rows.values():
            if row.status != "FAIL" and row.runs:
                if completed:
                    row.status = "PASS"
                elif self.stop_requested():
                    row.status = "stopped"          # a defect elsewhere ended the run
                else:
                    row.status = "partial"          # the time budget ran out
        # Execution times are measured one at a time, after the parallel checks,
        # so they aren't distorted by the other workers.
        for ctx in ctxs:
            t = ctx.get("timing")
            if t:
                row = self.rows[ctx["case"].name]
                row.orig_ms = report.time_minivm(VM or MINIVM, t[0], t[2])
                row.opt_ms = report.time_minivm(VM or MINIVM, t[1], t[2])
        return not self.defects

    def report(self, elapsed):
        out = sys.stderr
        rows = sorted(self.rows.values(), key=lambda r: r.name)
        print(report.render(rows, title="evaluate: results per program "
                                         "(cycles and run times on the example data)"), file=out)
        s = self.stats
        print(f"checked {s['checked']} runs ({s.get('nonempty', 0)} with non-empty results), "
              f"skipped {s['skipped']} (original errored), "
              f"{len(self.defects)} defect(s), {elapsed:.1f}s", file=out)
        print(f"tiers run: {' > '.join(self.tiers_run)}", file=out)
        for name, msg, data, opt in self.defects[:20]:
            print(f"DEFECT {name}: {msg}", file=out)
            if data:
                print(f"  reproduce: bin/minivm {opt} {data}", file=out)


def main(argv=None):
    p = argparse.ArgumentParser(prog="evaluate", description=__doc__.splitlines()[0])
    p.add_argument("optimizer")
    p.add_argument("--programs", action="append",
                   help="directory of .mini programs, or one .mini file; repeatable (default: examples/programs and tests/programs)")
    p.add_argument("--schema", default=os.path.join(ROOT, "examples", "schema.json"))
    p.add_argument("--data", default=os.path.join(ROOT, "examples", "data.json"))
    p.add_argument("--seeds", type=int, default=int(os.environ.get("EVAL_SEEDS", 25)),
                   help="generated datasets per profile per program")
    p.add_argument("--seed", type=int, default=int(os.environ.get("EVAL_SEED", 1)))
    p.add_argument("--budget", type=float, default=float(os.environ.get("EVAL_BUDGET", 100)),
                   help="seconds before stopping (the limit is 120)")
    p.add_argument("--jobs", type=int, default=0)
    p.add_argument("--keep-going", action="store_true", help="collect all defects")
    p.add_argument("-v", "--verbose", action="store_true")
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) < 1:
        p.print_usage(sys.stderr)
        return 2
    args = p.parse_args(argv)
    if not args.programs:
        args.programs = [os.path.join(ROOT, "examples", "programs"),
                         os.path.join(ROOT, "tests", "programs")]
    optimizer = args.optimizer
    if os.sep not in optimizer and os.path.exists(optimizer):
        optimizer = os.path.join(".", optimizer)
    if not os.path.exists(MINIVM):
        print(f"evaluate: {MINIVM} not found", file=sys.stderr)
        return 2
    global VM
    VM = _direct_binary()
    t0 = time.monotonic()
    ev = Evaluator(optimizer, args)
    ok = ev.run(corpus(args))
    ev.report(time.monotonic() - t0)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
