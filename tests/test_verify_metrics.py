"""scripts/dev/verify_metrics.py fails when a sort does not sort or does not finish."""

from __future__ import annotations

import csv
import runpy
import sys
from pathlib import Path

import pytest

from app.algos import registry
from app.core.step import Step

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "dev" / "verify_metrics.py"


def leaves_it_unsorted(a):
    yield Step("compare", (0, 1))


def loses_values(a):
    a[:] = [0] * len(a)
    yield Step("confirm", tuple(range(len(a))))


def raises_an_error(a):
    yield Step("compare", (0, 1))
    raise RuntimeError("broken")


def sorts_and_then_raises(error):
    def sort(a):
        a.sort()
        yield Step("confirm", tuple(range(len(a))))
        raise error

    return sort


@pytest.mark.parametrize(
    "error", [RuntimeError(), AssertionError(), RuntimeError("late"), SystemExit(0)]
)
def test_an_error_after_sorting_is_a_failure_with_or_without_a_text(
    monkeypatch, capsys, tmp_path, error
):
    registry.load_all_algorithms()
    monkeypatch.setitem(registry.REGISTRY, "Bubble Sort", sorts_and_then_raises(error))
    table = tmp_path / "rows.csv"
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--csv", str(table)])
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    assert stop.value.code == 1
    with table.open() as rows:
        failed = {row["algo"]: row["error"] for row in csv.DictReader(rows) if row["error"]}
    assert list(failed) == ["Bubble Sort"]
    assert "Bubble Sort" in capsys.readouterr().err


@pytest.mark.parametrize(
    "sort, code", [(None, 0), (leaves_it_unsorted, 1), (loses_values, 1), (raises_an_error, 1)]
)
def test_the_exit_code_tells_whether_every_result_is_sorted(
    monkeypatch, capsys, tmp_path, sort, code
):
    registry.load_all_algorithms()
    if sort:
        monkeypatch.setitem(registry.REGISTRY, "Bubble Sort", sort)
    table = tmp_path / "rows.csv"
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--csv", str(table)])
    try:
        runpy.run_path(str(SCRIPT), run_name="__main__")
        seen = 0
    except SystemExit as stop:
        seen = stop.code or 0
    assert bool(seen) == bool(code)
    assert "Bubble Sort" in table.read_text(), "the rows are saved either way"
    assert ("Bubble Sort" in capsys.readouterr().err) == bool(code)


def test_a_failure_in_one_preset_is_not_forgotten_after_the_next(monkeypatch, capsys):
    registry.load_all_algorithms()
    sort, runs = registry.REGISTRY["Bubble Sort"], []

    def fails_once(a):
        runs.append(1)
        return leaves_it_unsorted(a) if len(runs) == 1 else sort(a)

    monkeypatch.setitem(registry.REGISTRY, "Bubble Sort", fails_once)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--preset", "random", "reverse_run"])
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    assert stop.value.code == 1 and len(runs) == 2
    assert "Bubble Sort" in capsys.readouterr().err
