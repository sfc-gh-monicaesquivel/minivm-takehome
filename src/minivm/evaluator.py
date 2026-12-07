"""./evaluate OPTIMIZER: look for defects in an optimizer.

For every program in the corpus:
  1. Run `OPTIMIZER program.mini schema.json` once (the optimizer only sees
     the schema, so its output is the same for any data). A crash, a non-zero
     exit, no output, or more than 1 second is a defect.
  2. Run the original and the optimized program through bin/minivm on the real
     example data and on many generated table sets that satisfy the schema.
       - original errors           -> skip (anything goes)
       - optimized errors          -> defect
       - results differ (compare.py rules) -> defect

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

from . import compare, datagen, order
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


def run_optimizer(optimizer, program, schema, timeout=OPT_TIME_LIMIT):
    """Return (stdout, elapsed) or raise Defect."""
    best = None
    for attempt in range(2):          # one retry to absorb scheduler noise
        t0 = time.monotonic()
        try:
            r = subprocess.run([optimizer, program, schema], capture_output=True,
                               text=True, timeout=max(3 * timeout, 3))
        except subprocess.TimeoutExpired:
            raise Defect(f"optimizer did not finish within {3 * timeout:.0f}s")
        except OSError as e:
            raise Defect(f"optimizer could not be run: {e}")
        elapsed = time.monotonic() - t0
        if r.returncode != 0:
            raise Defect(f"optimizer exited {r.returncode}: {r.stderr.strip()[:500]}")
        if not r.stdout.strip():
            raise Defect("optimizer printed no program")
        best = (r.stdout, elapsed)
        if elapsed <= timeout:
            return best
    raise Defect(f"optimizer took {best[1]:.2f}s (limit {timeout:.0f}s)")


class Case:
    def __init__(self, name, program, schema, data):
        self.name, self.program, self.schema, self.data = name, program, schema, data


def corpus(args):
    cases = []
    for d in args.programs:
        for p in sorted(glob.glob(os.path.join(d, "*.mini"))):
            base = p[:-5]
            schema = base + ".schema.json" if os.path.exists(base + ".schema.json") else args.schema
            data = base + ".data.json" if os.path.exists(base + ".data.json") else args.data
            cases.append(Case(os.path.relpath(p, ROOT), p, schema, data))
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

    def log(self, msg):
        if self.args.verbose:
            print(msg, file=sys.stderr, flush=True)

    def defect(self, case, msg, data_path=None, opt_path=None):
        with self.lock:
            self.defects.append((case.name, msg, data_path, opt_path))

    # -- per program ------------------------------------------------------------

    def prepare(self, case):
        """Optimize once and instrument the original. Returns a job context."""
        text = open(case.program).read()
        try:
            opt_text, elapsed = run_optimizer(self.optimizer, case.program, case.schema)
        except Defect as e:
            self.defect(case, str(e))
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
        return {"case": case, "text": text, "opt": opt_path, "inst": inst_path, "info": info}

    def datasets(self, ctx):
        """Dataset specs: ('real', None) or (profile, seed); generated lazily in workers."""
        yield "real", None
        for seed in range(self.args.seeds):
            for prof in datagen.PROFILES:
                yield prof, self.args.seed + seed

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
        if self.defects and not self.args.keep_going:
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
                return                                   # original errors: anything goes
            if ctx["inst"]:
                with self.lock:
                    self.stats["instr_fallback"] += 1
            orig = res
        ncols = info.ncols if info else orig["ncols"]
        opt, err = run_minivm(ctx["opt"], data_path)
        with self.lock:
            self.stats["checked"] += 1
        if opt is None:
            self.defect(case, f"optimized program errors on {label}: {err}", data_path, ctx["opt"])
            return
        diff = compare.compare(orig, opt, ordered, cut, ncols, ranks)
        if diff:
            kind = "ordered" if ordered else "unordered"
            self.defect(case, f"results differ on {label} ({kind}): {diff}", data_path, ctx["opt"])
            return
        with self.lock:
            self.stats["nonempty"] = self.stats.get("nonempty", 0) + bool(orig["rows"])
        if label == "real":
            plain, _ = run_minivm(case.program, data_path)
            with self.lock:
                self.cycles.append((case.name, plain and plain.get("cycles"), opt.get("cycles")))

    # -- driver -------------------------------------------------------------------

    def run(self, cases):
        workers = self.args.jobs or max(2, os.cpu_count() or 2)
        with ThreadPoolExecutor(workers) as pool:
            ctxs = [c for c in pool.map(self.prepare, cases) if c]
            futures = []
            # interleave programs so a time-limited run still covers all of them
            gens = [(ctx, self.datasets(ctx)) for ctx in ctxs]
            while gens:
                for ctx, g in list(gens):
                    spec = next(g, None)
                    if spec is None:
                        gens.remove((ctx, g))
                        continue
                    futures.append(pool.submit(self.check, ctx, *spec))
            for f in as_completed(futures):
                f.result()
        return not self.defects

    def report(self, elapsed):
        out = sys.stderr
        for name, orig_c, opt_c in sorted(self.cycles):
            if orig_c and opt_c:
                print(f"  {name}: {orig_c} -> {opt_c} cycles ({orig_c / opt_c:.2f}x)", file=out)
        s = self.stats
        print(f"checked {s['checked']} runs ({s.get('nonempty', 0)} with non-empty results), "
              f"skipped {s['skipped']} (original errored), "
              f"{len(self.defects)} defect(s), {elapsed:.1f}s", file=out)
        for name, msg, data, opt in self.defects[:20]:
            print(f"DEFECT {name}: {msg}", file=out)
            if data:
                print(f"  reproduce: bin/minivm {opt} {data}", file=out)


def main(argv=None):
    p = argparse.ArgumentParser(prog="evaluate", description=__doc__.splitlines()[0])
    p.add_argument("optimizer")
    p.add_argument("--programs", action="append",
                   help="directory of .mini programs (default: examples/programs and tests/programs)")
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
