"""Recompute the results from the committed data and compare them with the committed files.

    python -m pip install -e ".[dev]"
    python reproduce.py

Every command runs in a temporary copy of the repository, after the outputs it should make have been deleted from that
copy, so a match cannot come from the committed file. Nothing in this folder is written and nothing is fetched.
One line per step says PASS or FAIL, with the time. The exit code is 0 only if every step passes.

What "the same" means: `results/verdict.json` byte for byte (line endings aside); every other table and summary with the
same files, columns, rows, keys and text, and each number within 1e-9 (absolute, or relative for numbers above 1);
the `seconds` fields of the summaries and the build time on the page are ignored.

    --keep       keep the temporary copy and print where it is
    --no-tests   leave out the test suite
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOL = 1e-9
IGNORED_KEYS = {"seconds"}  # run times
COPIED = ("SPEC.md", "REGISTERED.md", "pyproject.toml", "src", "data", "results", "checks", "tools", "docs", "dist", "paper")
FLAGS, PHASE = "data/external/route_corridor_flags.csv", "data/external/queens_redesign_phase.csv"
CHART, PAGE, VERDICT = "docs/img/event-study.png", "dist/index.html", "results/verdict.json"
NOT_RECOMPUTED = """Not recomputed here, and what it would take:
  - results/stretches/ (the check inside routes): python -m nbc.stretches all. Needs stretch speeds and violation
    counts from data.ny.gov (58t6-89vi, kufs-yh3x, kh8p-hcbm) that are not committed.
  - results/repeat/ (repeat fines): python -m nbc.repeat. Needs a month-by-month pull of kh8p-hcbm, 7.6 million records.
  - The tables in data/: python -m nbc.fetch, nbc.corridors fetch, nbc.queens fetch. The agencies revise these
    datasets, so a pull today need not give the same rows.
  - What the review reports in docs/ describe: their own scripts were not kept (the planted +1%, the 835 values).
  - paper/paper.pdf, which is printed from paper/paper.md. The numbers in the paper are checked above."""


# ------------------------------------------------------------------------------------------- comparing two files

def as_number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def number_gap(a: float, b: float) -> float:
    """Difference between two numbers: absolute up to size 1, relative above. NaN equals NaN."""
    if a == b or (a != a and b != b):
        return 0.0
    gap = abs(a - b) / max(1.0, abs(a), abs(b))
    return gap if gap == gap else float("inf")


def compare_json(a, b, where: str = "") -> tuple[float, list[str]]:
    """(largest number gap, problems) between two parsed JSON values; keys in IGNORED_KEYS are skipped."""
    if isinstance(a, dict) and isinstance(b, dict):
        ka, kb = set(a) - IGNORED_KEYS, set(b) - IGNORED_KEYS
        if ka != kb:
            return 0.0, [f"{where or '/'}: keys differ: {sorted(ka ^ kb)[:5]}"]
        parts = [compare_json(a[k], b[k], f"{where}/{k}") for k in sorted(ka)]
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return 0.0, [f"{where}: {len(a)} entries against {len(b)}"]
        parts = [compare_json(x, y, f"{where}/{i}") for i, (x, y) in enumerate(zip(a, b))]
    elif all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b)):
        gap = number_gap(float(a), float(b))
        return gap, ([] if gap <= TOL else [f"{where}: {a} against {b}"])
    else:
        return 0.0, ([] if type(a) is type(b) and a == b else [f"{where}: {a!r} against {b!r}"])
    return max((p[0] for p in parts), default=0.0), [m for p in parts for m in p[1]]


def compare_csv(a: Path, b: Path) -> tuple[float, list[str]]:
    with a.open(encoding="utf-8", newline="") as fa, b.open(encoding="utf-8", newline="") as fb:
        ra, rb = list(csv.reader(fa)), list(csv.reader(fb))
    if ra[:1] != rb[:1]:
        return 0.0, [f"{b.name}: columns differ"]
    if len(ra) != len(rb):
        return 0.0, [f"{b.name}: {len(ra) - 1} rows against {len(rb) - 1}"]
    worst, bad = 0.0, []
    for i, (x, y) in enumerate(zip(ra, rb), start=1):
        if len(x) != len(y):
            bad.append(f"{b.name}, line {i}: {len(x)} cells against {len(y)}")
            continue
        for u, v in zip(x, y):
            if u == v:
                continue
            nu, nv = as_number(u), as_number(v)
            gap = float("inf") if nu is None or nv is None else number_gap(nu, nv)
            worst = max(worst, gap)
            if gap > TOL:
                bad.append(f"{b.name}, line {i}: {u!r} against {v!r}")
    return worst, bad


def tables(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.suffix in (".csv", ".json")}


def compare_folder(new: Path, old: Path) -> tuple[bool, str]:
    names = tables(old)
    if tables(new) != names:
        return False, f"different files: {sorted(tables(new) ^ names)[:5]}"
    return compare_files([(new / n, old / n) for n in sorted(names)])


def compare_files(pairs: list[tuple[Path, Path]]) -> tuple[bool, str]:
    worst, bad = 0.0, []
    for new, old in pairs:
        if not new.exists():
            bad.append(f"{old.name} was not written")
            continue
        if old.suffix == ".json":
            gap, msgs = compare_json(json.loads(new.read_text(encoding="utf-8")),
                                     json.loads(old.read_text(encoding="utf-8")))
            msgs = [f"{old.name}{m}" for m in msgs]
        else:
            gap, msgs = compare_csv(new, old)
        worst, bad = max(worst, gap), bad + msgs
    if bad:
        return False, f"{len(bad)} differences, first: {bad[0]}"
    kinds = [f"{n} {ext.upper()}" for ext in ("csv", "json")
             if (n := sum(old.suffix == f".{ext}" for _, old in pairs))]
    return True, f"{' and '.join(kinds)} file{'s' if len(pairs) > 1 else ''} match, largest difference {worst:.1e}"


def same_text(new: Path, old: Path) -> bool:
    """Equal byte for byte once line endings are the same (git may check files out with CRLF)."""
    return new.read_bytes().replace(b"\r\n", b"\n") == old.read_bytes().replace(b"\r\n", b"\n")


def strip_build_time(html: str) -> str:
    return re.sub(r"Built \d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC", "Built", html)


# ------------------------------------------------------------------------------------------------------- the steps

class Run:
    def __init__(self, work: Path):
        self.work, self.failed, self.passed = work, 0, 0
        self.env = dict(os.environ, PYTHONPATH=str(work / "src"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

    def python(self, *args: str, cwd: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *args], cwd=cwd or self.work, env=env or self.env, text=True,
                              encoding="utf-8", errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def step(self, name: str, args: list[str] | None, check, **kw) -> None:
        """Run one command, then `check(output) -> (ok, note)`; print one line."""
        t0 = time.time()
        try:
            out = self.python(*args, **kw) if args else None
            if out is not None and out.returncode != 0:
                tail = [x for x in out.stdout.strip().splitlines() if x.strip()][-1:] or ["no output"]
                ok, note = False, f"exit {out.returncode}: {tail[0][:200]}"
            else:
                ok, note = check(out.stdout if out else "")
        except Exception as e:  # noqa: BLE001  a broken step is a FAIL line, and the next steps still run
            ok, note = False, f"{type(e).__name__}: {e}"
        self.passed, self.failed = self.passed + ok, self.failed + (not ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name:<34} {time.time() - t0:6.1f} s  {note}", flush=True)


def git_status() -> str | None:
    try:
        return subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, text=True, encoding="utf-8", check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def make_copy(work: Path) -> None:
    ignore = shutil.ignore_patterns("__pycache__", "raw", "*.egg-info")
    for name in COPIED:
        src = ROOT / name
        shutil.copytree(src, work / name, ignore=ignore) if src.is_dir() else shutil.copy2(src, work / name)
    for stage in ("design", "confirm", "heldout", "robust", "corridors", "queens_phase"):
        for name in tables(work / "results" / stage):
            (work / "results" / stage / name).unlink()
    for name in (VERDICT, FLAGS, PHASE, CHART, PAGE):
        (work / name).unlink()


def last_line(out: str) -> str:
    return ([x for x in out.strip().splitlines() if x.strip()] or [""])[-1].strip("= ")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--keep", action="store_true", help="keep the temporary copy")
    ap.add_argument("--no-tests", action="store_true", help="leave out the test suite")
    args = ap.parse_args()
    before, t0 = git_status(), time.time()
    work = Path(tempfile.mkdtemp(prefix="nyc-bus-camera-effect-"))
    try:
        make_copy(work)
        r = Run(work)

        def folder(name):
            return lambda out: compare_folder(work / "results" / name, ROOT / "results" / name)

        def with_table(name, extra):
            def check(out):
                a = compare_folder(work / "results" / name, ROOT / "results" / name)
                b = compare_files([(work / extra, ROOT / extra)])
                return a[0] and b[0], f"{a[1]}; {Path(extra).name}: {b[1]}"
            return check

        def verdict(out):
            ok = same_text(work / VERDICT, ROOT / VERDICT)
            head = json.loads((work / VERDICT).read_text(encoding="utf-8"))["headline"]["verdict"]
            return ok, f"verdict.json {'is' if ok else 'is NOT'} the same byte for byte; it reads \"{head}\""

        def chart(out):
            n = (work / CHART).stat().st_size
            return n > 10_000, f"drawn ({n:,} bytes); the image is not compared, the table behind it is (confirm)"

        def web_page(out):
            new, old = ((d / PAGE).read_text(encoding="utf-8") for d in (work, ROOT))
            ok = strip_build_time(new) == strip_build_time(old)
            return ok, "the same apart from the build time" if ok else "differs from the committed page"

        def code_in_copy(out):
            return Path(last_line(out)).is_relative_to(work), "the steps below run the copy's own code, on a fresh copy"

        r.step("setup", ["-c", "import numpy, pandas, pyarrow, requests, matplotlib, nbc; print(nbc.__path__[0])"],
               code_in_copy)
        r.step("design run (first ten routes)", ["-m", "nbc.run", "design"], folder("design"))
        r.step("main result", ["-m", "nbc.run", "confirm"], folder("confirm"))
        r.step("held-out routes", ["-m", "nbc.run", "heldout"], folder("heldout"))
        r.step("verdict", ["-m", "nbc.verdict"], verdict)
        r.step("checks added later", ["-m", "nbc.robust"], folder("robust"))
        r.step("fixed cameras and new lanes", ["-m", "nbc.corridors"], with_table("corridors", FLAGS))
        r.step("Queens redesign", ["-m", "nbc.queens"], with_table("queens_phase", PHASE))
        r.step("comparison routes counted", ["checks/comparison_routes.py", "--check"],
               lambda out: (True, "the same as checks/comparison_routes.json"))
        r.step("who is in the average", ["checks/who_is_in_the_average.py", "--check"], lambda out: (True, last_line(out)))
        r.step("other random draws", ["checks/random_draws.py", "--check"], lambda out: (True, last_line(out)))
        r.step("numbers in the paper", ["checks/paper_numbers.py"], lambda out: (True, last_line(out)))
        r.step("list of what was fixed in advance", ["checks/registered.py", "--check"],
               lambda out: (True, last_line(out)))
        r.step("chart", ["tools/readme_chart.py"], chart)
        r.step("page", ["-m", "nbc.page"], web_page)
        if not args.no_tests:
            env = dict(r.env, PYTHONPATH=str(ROOT / "src"))
            r.step("tests", ["-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/"],
                   lambda out: (True, last_line(out)), cwd=ROOT, env=env)
        if before is not None:
            r.step("this folder left as it was", None,
                   lambda out: (git_status() == before, "git status is the same before and after"))
    finally:
        if args.keep:
            print(f"temporary copy kept: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    print(f"\n{r.passed} passed, {r.failed} failed, {time.time() - t0:.0f} s in all.\n\n{NOT_RECOMPUTED}")
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
