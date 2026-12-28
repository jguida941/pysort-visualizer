"""Timing contract across real single and dual playback, display and CSV."""

import csv
from unittest.mock import patch

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QLabel

from app.algos.registry import REGISTRY, load_all_algorithms
from app.core import benchmark
from app.core.benchmark import Measurement, measure_sort
from app.ui_compare.window import CompareView
from app.ui_shared.pane import Pane
from app.ui_single.window import SuiteWindow

load_all_algorithms()
DATA = (5, 1, 3, 2, 1)


@pytest.fixture
def isolated(qapp, tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "clock.ini"), QSettings.Format.IniFormat)
    settings.setValue("compare/seed", 42)
    settings.setValue("compare/left", "Bubble Sort")
    settings.setValue("compare/right", "Selection Sort")
    for module in ("app.core.base", "app.ui_single.window", "app.ui_compare.window"):
        monkeypatch.setattr(module + ".QSettings", lambda *_: settings)


def wait_for_result(viz):
    for _ in range(200):
        row = viz.get_last_run_benchmark_row()
        if row:
            return dict(zip(viz.benchmark_header(), row, strict=True))
        QTest.qWait(10)
    pytest.fail("no measurement arrived")


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_every_generator_finishes_on_fresh_copies(name):
    steps = len(list(REGISTRY[name](list(DATA))))
    result = measure_sort(REGISTRY[name], DATA, steps)
    assert result.trials == 7 and result.median_ns is not None and not result.error


def test_median_excludes_warmup_and_checks_every_trial(monkeypatch):
    durations = [999999, 4, 6, 5, 1, 2, 3, 10000]
    ticks = iter(t for d in durations for t in (0, d))
    monkeypatch.setattr(benchmark, "thread_time_ns", lambda: next(ticks))
    inputs = []

    def sort(data):
        assert tuple(data) == DATA
        inputs.append(data)
        data.sort()
        yield None

    assert measure_sort(sort, DATA, 1) == Measurement(4, 7)
    assert len({id(data) for data in inputs}) == 8


@pytest.mark.parametrize("defect", ["exception", "wrong values", "missing step"])
def test_single_bad_sample_invalidates_the_median(defect):
    calls = 0

    def sort(data):
        nonlocal calls
        calls += 1
        data.sort()
        if calls == 6:
            if defect == "exception":
                raise RuntimeError("failed after sorting")
            if defect == "wrong values":
                data[0] -= 1
            if defect == "missing step":
                return
        yield None

    result = measure_sort(sort, DATA, 1)
    assert result.median_ns is None
    assert result.trials == 4 and "trial 5" in result.error


@pytest.mark.parametrize("fps", [10, 50])
def test_single_display_and_export_share_one_measurement(isolated, tmp_path, fps, monkeypatch):
    window = SuiteWindow()
    window.select_algorithm("Bubble Sort")
    viz = window.viz
    ticks = iter(range(0, 16 * 123456, 123456))
    monkeypatch.setattr(benchmark, "thread_time_ns", lambda: next(ticks))
    viz.set_fps(fps)
    viz.prime_external_run(list(DATA))
    assert "Pending" in viz.chip_cpu.text()
    for _ in range(viz.total_steps()):
        viz.transport.step_forward()
    row = wait_for_result(viz)
    assert viz.findChild(QLabel, "chipTime") is None
    assert "Execution Time" in viz.chip_cpu.text()
    assert "Median CPU time across seven runs" in viz.chip_cpu.toolTip()
    assert viz.pane.logical_seconds() == pytest.approx(viz.total_steps() / fps)
    assert "123.5 µs" in viz.chip_cpu.text()
    assert row["duration_cpu_ms"] == "0.123456"
    assert float(row["duration_visual_ms"]) == pytest.approx(viz.total_steps() * 1000 / fps)
    path = tmp_path / "single.csv"
    with patch("app.core.base.QFileDialog.getSaveFileName", return_value=(str(path), "")):
        viz.btn_benchmark.click()
    with path.open() as fh:
        assert list(csv.DictReader(fh)) == [{k: str(v) for k, v in row.items()}]
    viz.transport.reset()
    assert viz.get_last_run_benchmark_row() is None
    assert "Pending" in viz.chip_cpu.text()
    window.close()


def test_compare_separate_results_and_csv_even_if_one_trial_fails(isolated, tmp_path):
    view = CompareView()
    view.show()
    assert not view._input_debounce_timer.isActive()
    view.prepare_dataset(list(DATA))
    left, right = view._left.visualizer, view._right.visualizer

    def broken_copy(data):
        raise RuntimeError("timed pass failed")

    # Playback already has a correct trace. Only the independent run fails.
    right.algo_func = broken_copy
    for _ in range(max(left.total_steps(), right.total_steps())):
        view.controller.step_forward()
    good, bad = wait_for_result(left), wait_for_result(right)
    assert good["sorted"] == good["playback_sorted"] == bad["playback_sorted"] == 1
    assert good["cpu_trials"] == 7 and good["duration_cpu_ms"]
    assert bad["sorted"] == 0 and bad["duration_cpu_ms"] == ""
    assert "timed pass failed" in bad["error"]
    assert "Failed" in right.chip_cpu.text()
    assert "Failed" not in left.chip_cpu.text()
    for viz in (left, right):
        assert viz.findChild(QLabel, "chipTime") is None
        assert viz.chip_cpu.isVisible() and "Execution Time" in viz.chip_cpu.text()
    target = tmp_path / "compare.csv"
    with (
        patch.object(view, "_prompt_benchmark_path", return_value=target),
        patch.object(view, "_show_message"),
    ):
        view.benchmark_button.click()
    with target.open() as fh:
        rows = list(csv.DictReader(fh))
    assert [r["context"] for r in rows] == ["left", "right"]
    assert rows[0]["duration_cpu_ms"] == good["duration_cpu_ms"]
    assert rows[1]["error"] == bad["error"] and rows[1]["sorted"] == "0"
    view.array_edit.setText("2,1")
    assert view._collect_benchmark_row(view._left, "left") is None
    right.algo_func = REGISTRY[right.title]
    view.prepare_dataset(list(DATA))
    view.reset_button.click()
    assert all(v.get_last_run_benchmark_row() is None for v in (left, right))
    view.close()


def test_late_measurement_cannot_replace_new_run(isolated):
    window = SuiteWindow()
    viz = window.viz
    with patch("app.core.base.submit") as submit:
        for values in ([3, 2, 1], [2, 1]):
            viz.prime_external_run(values)
            for _ in range(viz.total_steps()):
                viz.transport.step_forward()
        old, new = (call.args[0]["run"] for call in submit.call_args_list)
    assert viz.get_last_run_benchmark_row() is None
    viz._receive_measurement(new, Measurement(42000, 7))
    viz._receive_measurement(old, Measurement(90000, 7))
    assert "42.0 µs" in viz.chip_cpu.text()
    window.close()


def test_live_compare_clocks_with_matching_inputs(isolated):
    view = CompareView()
    view.fps_slider.setValue(60)
    view.prepare_dataset(list(DATA))
    left, right = view._left.visualizer, view._right.visualizer
    view.start_button.click()
    rows = [wait_for_result(viz) for viz in (left, right)]
    for viz, row in zip((left, right), rows, strict=True):
        assert tuple(viz._initial_array) == DATA
        assert row["sorted"] == row["playback_sorted"] == 1
        assert row["cpu_trials"] == 7
        assert float(row["duration_wall_ms"]) > 0
        assert float(row["duration_visual_ms"]) == pytest.approx(
            row["steps"] * 1000 / 60, abs=0.001
        )
        assert viz._benchmark_last_snapshot["measurement"].display() in viz.chip_cpu.text()
    assert rows[0]["steps"] != rows[1]["steps"]
    view.close()


def test_compare_uses_one_player_per_side_after_switch_and_reset(isolated):
    view = CompareView()
    view.show()
    view.prepare_dataset(list(DATA))
    for name in ("Bubble Sort", "Quick Sort"):
        view.left_combo.setCurrentIndex(view.left_combo.findData(name))
        view.controller.step_forward()
        for state, pane in ((view._left, view.left_pane), (view._right, view.right_pane)):
            viz = state.visualizer
            assert viz.findChildren(Pane) == [pane]
            assert pane is viz.pane
            assert pane.step_index() == 1
            assert pane.logical_seconds() == pytest.approx(1 / pane.visual_fps)
            state.details_button.setChecked(True)
            assert viz.chip_cpu.isVisible()
            assert [
                label for label in viz.stat_chips.findChildren(QLabel) if label.isVisible()
            ] == [viz.chip_cpu]
        view.reset_button.click()
        for pane in (view.left_pane, view.right_pane):
            assert pane.step_index() == 0
            assert pane.logical_seconds() == 0
    view.close()
