#!/usr/bin/env python3
"""Per-file pytest gate for pysort-visualizer (Phase 0.5 gate hygiene).

Why per-file?  A whole-suite ``pytest -q`` hangs/segfaults on this repo: a few
legacy scripts call ``app.exec()`` at import time and one module segfaults on a
module-level UI import (those are quarantined -- see ``QUARANTINED`` below and
the matching ``collect_ignore`` literal in ``tests/conftest.py``).  Even with
the quarantine in place, running the remaining modules together can still
segfault on shared-QApplication teardown, so this runner executes every
collectible test module in its *own* offscreen-Qt subprocess.

It records a baseline of ``{status, failed-node-ids}`` per file and, in the
default (compare) mode, exits non-zero when some file *regresses*: a new
failing file, a newly failing node id, or a status that got strictly worse
(e.g. ``PASS -> FAIL`` / ``PASS -> TIMEOUT`` / ``FAIL -> CRASH``).  It also exits
non-zero when the baseline is out of date, because a known failure that now
passes could break again unnoticed, and a listed file that is gone tests nothing.

Usage::

    python scripts/dev/gate.py                 # compare against baseline, gate
    python scripts/dev/gate.py --update-baseline
    python scripts/dev/gate.py --jobs 8

Stdlib only; ruff- and mypy-strict clean.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# --- locations ---------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
TESTS_DIR = REPO_ROOT / "tests"
DEFAULT_BASELINE = Path(__file__).resolve().parent / "gate_baseline.json"

# --- quarantine --------------------------------------------------------------

# Modules skipped by the runner because they break collection: module-level
# ``app.exec()`` (hangs) or a module-level UI import that segfaults.  This is
# the single source of truth; ``tests/conftest.py`` keeps its own literal
# ``collect_ignore`` list with a cross-reference comment (conftest importing
# scripts/ would be fragile), so keep the two in sync.
QUARANTINED: frozenset[str] = frozenset(
    {
        "final_test.py",
        "test_fixed_shortcuts.py",
        "test_shortcuts_debug.py",
        "test_ui_launch.py",
    }
)

# pytest's default ``python_files`` patterns (pyproject.toml sets no override).
_TEST_GLOBS: tuple[str, ...] = ("test_*.py", "*_test.py")

PER_FILE_TIMEOUT_S = 600

# --- statuses ----------------------------------------------------------------

PASS = "PASS"
FAIL = "FAIL"
ERROR = "ERROR"  # collection / usage / internal pytest error (rc 2,3,4)
NOTESTS = "NOTESTS"  # rc 5: nothing collected
TIMEOUT = "TIMEOUT"
CRASH = "CRASH"  # killed by signal (e.g. SIGSEGV)

# Badness ranking: a strictly higher current rank than baseline == regression.
_RANK: dict[str, int] = {
    PASS: 0,
    NOTESTS: 1,
    FAIL: 2,
    ERROR: 3,
    TIMEOUT: 4,
    CRASH: 5,
}

# --- parsing helpers ---------------------------------------------------------

# The final pytest summary bar, e.g. ``===== 1 failed, 20 passed in 0.34s =====``.
_SUMMARY_LINE_RE = re.compile(r"=+.*\bin\b\s+[\d.]+s")
_COUNT_RE = re.compile(r"(\d+)\s+(passed|failed|error|errors|skipped)")


def _node_id(line: str) -> str | None:
    """Extract a node id from a ``-rfE`` short-summary line, else ``None``.

    Lines look like ``FAILED tests/x.py::test - AssertionError: ...`` or
    ``ERROR tests/x.py::test``.  The reason (if any) follows a literal
    ``" - "``; node ids never contain that, so splitting on it keeps ids that
    themselves contain spaces (e.g. parametrized ``[a b]``) intact.
    """
    for keyword in ("FAILED ", "ERROR "):
        if line.startswith(keyword):
            return line[len(keyword) :].split(" - ", 1)[0].strip()
    return None


def _parse_counts(text: str) -> tuple[int, int, int, int]:
    """Return ``(passed, failed, errors, skipped)`` from pytest output."""
    summary = ""
    for raw in text.splitlines():
        line = raw.strip()
        if _SUMMARY_LINE_RE.search(line):
            summary = line  # keep the last matching bar
    passed = failed = errors = skipped = 0
    for match in _COUNT_RE.finditer(summary):
        count = int(match.group(1))
        kind = match.group(2)
        if kind == "passed":
            passed = count
        elif kind == "failed":
            failed = count
        elif kind in ("error", "errors"):
            errors = count
        elif kind == "skipped":
            skipped = count
    return passed, failed, errors, skipped


# --- run results -------------------------------------------------------------


@dataclass(frozen=True)
class RunResult:
    """Outcome of running one test file in its own subprocess."""

    relpath: str
    status: str
    failed: tuple[str, ...]
    passed: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0
    returncode: int | None = None
    duration_s: float = 0.0

    def short(self) -> str:
        """Compact ``STATUS`` / ``STATUS(n)`` display for the delta table."""
        if self.status in (FAIL, ERROR) and self.failed:
            return f"{self.status}({len(self.failed)})"
        return self.status


@dataclass(frozen=True)
class BaselineEntry:
    status: str
    failed: tuple[str, ...] = ()

    def short(self) -> str:
        if self.status in (FAIL, ERROR) and self.failed:
            return f"{self.status}({len(self.failed)})"
        return self.status


def _python() -> str:
    """Prefer the repo's ``.venv`` interpreter; fall back to the current one."""
    candidate = REPO_ROOT / ".venv" / "bin" / "python"
    return str(candidate) if candidate.exists() else sys.executable


def discover() -> list[str]:
    """Return sorted test-module filenames pytest would collect, minus quarantine."""
    names: set[str] = set()
    for pattern in _TEST_GLOBS:
        for path in TESTS_DIR.glob(pattern):
            if path.name == "conftest.py" or path.name in QUARANTINED:
                continue
            names.add(path.name)
    return sorted(names)


def run_file(name: str, python: str) -> RunResult:
    """Run one test module in an isolated offscreen-Qt subprocess."""
    relpath = f"tests/{name}"
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    cmd = [
        python,
        "-m",
        "pytest",
        relpath,
        "-q",
        "--no-header",
        "--tb=no",
        "-rfE",
        "-p",
        "no:cacheprovider",
    ]
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=PER_FILE_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return RunResult(relpath, TIMEOUT, (), duration_s=time.monotonic() - start)

    duration = time.monotonic() - start
    output = f"{proc.stdout}\n{proc.stderr}"
    nodes = sorted({n for n in (_node_id(line) for line in output.splitlines()) if n})
    passed, failures, errors, skipped = _parse_counts(output)
    rc = proc.returncode
    if rc < 0:
        status = CRASH
    elif rc == 0:
        status = PASS
    elif rc == 1:
        status = FAIL
    elif rc == 5:
        status = NOTESTS
    else:  # 2 interrupted, 3 internal, 4 usage
        status = ERROR
    return RunResult(
        relpath,
        status,
        tuple(nodes),
        passed=passed,
        failures=failures,
        errors=errors,
        skipped=skipped,
        returncode=rc,
        duration_s=duration,
    )


def run_all(names: list[str], python: str, jobs: int) -> dict[str, RunResult]:
    """Run every discovered file, up to ``jobs`` at a time; keyed by relpath."""
    results: dict[str, RunResult] = {}
    workers = max(1, jobs)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        submitted: dict[concurrent.futures.Future[RunResult], str] = {
            pool.submit(run_file, name, python): name for name in names
        }
        for future in concurrent.futures.as_completed(submitted):
            result = future.result()
            results[result.relpath] = result
    return results


# --- baseline i/o ------------------------------------------------------------

_BASELINE_COMMENT = (
    "Phase 0.5 per-file pytest gate baseline. Regenerate with "
    "`python scripts/dev/gate.py --update-baseline`. Status is per-module; `failed` "
    "lists failing/erroring node ids. `pytest -q` on the whole suite hangs, so "
    "each module is run isolated (see scripts/dev/gate.py)."
)


def write_baseline(path: Path, results: dict[str, RunResult]) -> None:
    files = {
        relpath: {"status": result.status, "failed": list(result.failed)}
        for relpath, result in sorted(results.items())
    }
    document = {
        "_comment": _BASELINE_COMMENT,
        "quarantined": sorted(QUARANTINED),
        "files": files,
    }
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_baseline(path: Path) -> dict[str, BaselineEntry]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    files = raw.get("files") if isinstance(raw, dict) else None
    if not isinstance(files, dict):
        raise SystemExit(f"gate: malformed baseline (no 'files' map): {path}")
    entries: dict[str, BaselineEntry] = {}
    for key, value in files.items():
        if not isinstance(key, str) or not isinstance(value, dict):
            continue
        status = value.get("status")
        failed = value.get("failed", [])
        status_s = status if isinstance(status, str) else ERROR
        failed_t = (
            tuple(sorted(f for f in failed if isinstance(f, str)))
            if isinstance(failed, list)
            else ()
        )
        entries[key] = BaselineEntry(status_s, failed_t)
    return entries


# --- comparison --------------------------------------------------------------

SAME = "SAME"
IMPROVED = "IMPROVED"
REGRESSION = "REGRESSION"
NEW_PASS = "NEW-PASS"
NEW_FAIL = "NEW-FAIL"
MISSING = "MISSING"  # in baseline but not discovered now


@dataclass(frozen=True)
class Delta:
    relpath: str
    base: str
    current: str
    verdict: str
    detail: str = ""
    regressed: bool = field(default=False)


def _passing(status: str) -> bool:
    return status in (PASS, NOTESTS)


def compare(
    baseline: dict[str, BaselineEntry], current: dict[str, RunResult]
) -> list[Delta]:
    deltas: list[Delta] = []
    for relpath in sorted(set(baseline) | set(current)):
        base = baseline.get(relpath)
        cur = current.get(relpath)

        if cur is None:  # file vanished from discovery
            assert base is not None
            deltas.append(Delta(relpath, base.short(), "-", MISSING))
            continue

        if base is None:  # newly discovered file
            if _passing(cur.status):
                deltas.append(Delta(relpath, "-", cur.short(), NEW_PASS))
            else:
                deltas.append(
                    Delta(relpath, "-", cur.short(), NEW_FAIL, regressed=True)
                )
            continue

        base_rank = _RANK.get(base.status, _RANK[ERROR])
        cur_rank = _RANK.get(cur.status, _RANK[ERROR])
        new_nodes = sorted(set(cur.failed) - set(base.failed))
        fixed_nodes = sorted(set(base.failed) - set(cur.failed))

        if cur_rank > base_rank:
            deltas.append(
                Delta(
                    relpath,
                    base.short(),
                    cur.short(),
                    REGRESSION,
                    detail=f"{base.status}->{cur.status}",
                    regressed=True,
                )
            )
        elif new_nodes:
            deltas.append(
                Delta(
                    relpath,
                    base.short(),
                    cur.short(),
                    REGRESSION,
                    detail="new: " + ", ".join(new_nodes),
                    regressed=True,
                )
            )
        elif cur_rank < base_rank:
            deltas.append(
                Delta(
                    relpath,
                    base.short(),
                    cur.short(),
                    IMPROVED,
                    detail=f"{base.status}->{cur.status}",
                )
            )
        elif fixed_nodes:
            deltas.append(
                Delta(
                    relpath,
                    base.short(),
                    cur.short(),
                    IMPROVED,
                    detail="fixed: " + ", ".join(fixed_nodes),
                )
            )
        else:
            deltas.append(Delta(relpath, base.short(), cur.short(), SAME))
    return deltas


# --- reporting ---------------------------------------------------------------


def print_table(deltas: list[Delta]) -> None:
    name_w = max((len(d.relpath) for d in deltas), default=4)
    base_w = max((len(d.base) for d in deltas), default=8)
    cur_w = max((len(d.current) for d in deltas), default=7)
    header = f"{'FILE':<{name_w}}  {'BASELINE':<{base_w}}  {'CURRENT':<{cur_w}}  VERDICT"
    print(header)
    print("-" * len(header))
    for d in deltas:
        row = (
            f"{d.relpath:<{name_w}}  {d.base:<{base_w}}  "
            f"{d.current:<{cur_w}}  {d.verdict}"
        )
        if d.detail:
            row += f"  [{d.detail}]"
        print(row)


def print_update_summary(results: dict[str, RunResult]) -> None:
    for relpath in sorted(results):
        result = results[relpath]
        print(f"  {relpath:<40}  {result.short()}")


# --- cli ---------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--update-baseline",
        action="store_true",
        help="regenerate the baseline from the current run and exit",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=4,
        help="number of test files to run concurrently (default 4)",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=DEFAULT_BASELINE,
        help="path to the baseline JSON (default scripts/gate_baseline.json)",
    )
    args = parser.parse_args(argv)
    update: bool = bool(args.update_baseline)
    jobs: int = int(args.jobs)
    baseline_path: Path = args.baseline

    names = discover()
    if not names:
        print(f"gate: no tests found in {TESTS_DIR}", file=sys.stderr)
        return 2
    python = _python()
    results = run_all(names, python, jobs)

    if update:
        write_baseline(baseline_path, results)
        print(f"Updated baseline: {baseline_path}  ({len(results)} files)")
        print_update_summary(results)
        return 0

    if not baseline_path.exists():
        print(
            f"gate: baseline {baseline_path} not found; run --update-baseline first",
            file=sys.stderr,
        )
        return 2

    baseline = load_baseline(baseline_path)
    deltas = compare(baseline, results)
    print_table(deltas)

    regressions = [d for d in deltas if d.regressed]
    improvements = [d for d in deltas if d.verdict in (IMPROVED, NEW_PASS)]
    missing = [d for d in deltas if d.verdict == MISSING]
    print(
        f"\n{len(results)} files run | {len(regressions)} regressions | "
        f"{len(improvements)} improvements | {len(missing)} missing"
    )
    outdated = [d for d in deltas if d.verdict in (IMPROVED, MISSING)]
    if regressions:
        for d in regressions:
            print(f"REGRESSION {d.relpath}: {d.base} -> {d.current}  {d.detail}")
        print("GATE: FAIL")
        return 1
    if outdated:
        print("The baseline is out of date: " + ", ".join(f"{d.relpath} {d.verdict}" for d in outdated))
        print("Check that this is intended, then run scripts/dev/gate.py --update-baseline")
        print("GATE: FAIL")
        return 1
    print("GATE: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
