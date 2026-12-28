"""Wave 3 (S1.4) tests: sidebar shell, set_algorithm, chips, persistence.

Constructs :class:`SuiteWindow` offscreen. Snapshots and restores every
QSettings key touched so the developer's stored prefs are never clobbered.
"""

from __future__ import annotations

import re
from collections.abc import Generator

import pytest
from PyQt6.QtCore import QSettings, Qt

from app.algos.registry import INFO, REGISTRY, load_all_algorithms
from app.ui_shared.constants import APP_NAME, ORG_NAME
from app.ui_single.window import SuiteWindow

load_all_algorithms()


@pytest.fixture()
def clean_settings() -> Generator[QSettings, None, None]:
    """Snapshot and restore the QSettings keys the single window touches."""
    settings = QSettings(ORG_NAME, APP_NAME)
    keys = (
        "ui/theme",
        "single/selected_algo",
        "single/hud_visible",
        "main/geometry",
        "viz/last_input",
        "viz/preset",
        "viz/seed",
        "viz/fps",
        "viz/show_values",
    )
    saved = {key: settings.value(key) for key in keys}
    yield settings
    for key, value in saved.items():
        if value is None:
            settings.remove(key)
        else:
            settings.setValue(key, value)
    settings.sync()


def _last_value(label) -> str:
    """Return the trailing <span> payload of a stat chip's rich text."""
    spans = re.findall(r">([^<]+)</span>", label.text())
    return spans[-1] if spans else ""


def test_sidebar_populates_13_algos_in_3_categories(qapp, clean_settings) -> None:
    window = SuiteWindow()
    try:
        sidebar = window._sidebar
        categories = [
            sidebar.topLevelItem(i).text(0) for i in range(sidebar.topLevelItemCount())
        ]
        assert categories == ["Comparison", "Non-comparison", "Hybrid"]

        keys: list[str] = []
        for i in range(sidebar.topLevelItemCount()):
            top = sidebar.topLevelItem(i)
            # Categories are not selectable.
            assert not (top.flags() & Qt.ItemFlag.ItemIsSelectable)
            for j in range(top.childCount()):
                key = top.child(j).data(0, Qt.ItemDataRole.UserRole)
                assert key in REGISTRY
                keys.append(key)

        assert len(keys) == len(INFO) == 13
        assert len(set(keys)) == 13
    finally:
        window.close()


def test_set_algorithm_keeps_dataset(qapp, clean_settings) -> None:
    window = SuiteWindow()
    try:
        viz = window.viz
        dataset = [5, 3, 8, 1, 9, 2, 7, 4]
        viz.prime_external_run(dataset)
        viz.pane.reset()

        before = list(viz._initial_array)
        # Advance a few steps so the switch has real state to clear.
        for _ in range(5):
            viz.pane.step_forward()
        assert viz.player_step_index() > 0

        viz.set_algorithm("Quick Sort", keep_dataset=True)

        # Same initial array replayed; state identical to a fresh Reset.
        assert list(viz._initial_array) == before
        assert viz.title == "Quick Sort"
        assert viz.player_step_index() == 0
        assert viz._comparisons == 0
        assert viz._swaps == 0
        assert viz._writes == 0
    finally:
        window.close()


def test_selected_algo_persists_round_trip(qapp, clean_settings) -> None:
    first = SuiteWindow()
    try:
        first.select_algorithm("Heap Sort")
        assert first.viz.title == "Heap Sort"
        first._settings.sync()  # flush the write to disk
    finally:
        first.close()

    second = SuiteWindow()
    try:
        assert second.viz.title == "Heap Sort"
    finally:
        second.close()


def test_chips_update_after_stepping(qapp, clean_settings) -> None:
    window = SuiteWindow()
    try:
        viz = window.viz
        viz.prime_external_run([5, 2, 9, 1, 5, 6, 3, 8])
        viz.pane.reset()
        for _ in range(10):
            viz.pane.step_forward()

        assert _last_value(viz.chip_comparisons) == str(viz._comparisons)
        assert _last_value(viz.chip_swaps) == str(viz._swaps)
        assert _last_value(viz.chip_writes) == str(viz._writes)
        # The steps chip tracks the player position.
        assert _last_value(viz.chip_steps).startswith(str(viz.player_step_index()))
    finally:
        window.close()


# ---- Wave-3 review-round pins (codex findings #1-#4) ----


def test_switch_keeps_toolbar_step_enabled(qapp, clean_settings) -> None:
    """Finding #1: after a sidebar switch the toolbar step button must agree
    with the keyboard shortcut (which lazy-primes) — not grey out."""
    window = SuiteWindow()
    try:
        viz = window.viz
        viz.prime_external_run([4, 1, 3, 2])
        viz.pane.reset()
        window.select_algorithm("Insertion Sort")

        assert viz.act_step_fwd.isEnabled(), "toolbar step-forward greyed out after switch"
        assert viz.btn_step_fwd.isEnabled()
        viz.act_step_fwd.trigger()  # must actually step via lazy prime
        assert viz.player_step_index() == 1
    finally:
        window.close()


def test_switch_clears_benchmark_snapshot(qapp, clean_settings) -> None:
    """Finding #2: a snapshot describes the PREVIOUS algorithm's run; keeping
    it across a switch would export old metrics under the new algo's name."""
    window = SuiteWindow()
    try:
        viz = window.viz
        viz._benchmark_last_snapshot = {"algo": viz.title, "sentinel": True}
        window.select_algorithm("Shell Sort")
        assert viz._benchmark_last_snapshot is None
    finally:
        window.close()


def test_switch_kills_finish_sweep(qapp, clean_settings) -> None:
    """Finding #4: a live finish-sweep timer must not survive a switch and
    stamp 'Array sorted!' / confirm highlights onto the fresh algorithm."""
    from PyQt6.QtTest import QTest

    window = SuiteWindow()
    try:
        viz = window.viz
        viz.prime_external_run([3, 1, 2])
        viz.pane.reset()
        viz._start_finish_animation()  # sweep timer now live
        QTest.qWait(60)

        window.select_algorithm("Merge Sort")
        QTest.qWait(300)  # a zombie timer would fire many ticks in here

        assert viz._finish_timer is None
        assert viz._confirm_indices == tuple()
        assert viz.lbl_narration.text() != "Array sorted!"
    finally:
        window.close()


def test_natural_completion_fires_finish_once(qapp, clean_settings, caplog) -> None:
    """codex W3 round-2 finding: a STREAMING run (total unknown) fired the
    finish path twice — _advance_step on StopIteration AND the player's
    completion callback — double-logging and overwriting the real benchmark
    snapshot with a phantom-id one. Natural completion must finish exactly once."""
    import logging

    window = SuiteWindow()
    try:
        viz = window.viz
        viz.le_input.setText("3,1,2")  # textEdited fix: no debounce armed
        assert viz._ensure_run_is_ready()
        assert viz._step_source is not None  # streaming source, total unknown

        with caplog.at_level(logging.INFO, logger="sorting_viz"):
            for _ in range(60):  # bubble on 3 elems finishes fast; extras no-op
                viz.pane.step_forward()

        finish_logs = [r for r in caplog.records if "Finished algo=" in r.getMessage()]
        assert len(finish_logs) == 1, f"finish fired {len(finish_logs)}x, expected once"
    finally:
        window.close()


def test_step_progress_is_separate_from_execution_time(qapp, clean_settings) -> None:
    window = SuiteWindow()
    try:
        viz = window.viz
        viz.prime_external_run([5, 2, 9, 1, 6, 3])
        for _ in range(7):
            viz.pane.step_forward()
        viz.pane.step_back()
        assert _last_value(viz.chip_steps) == f"6/{viz.total_steps()}"
        assert _last_value(viz.chip_cpu) == "Pending"
        assert [name for _, name in viz._stat_chip_specs] == [
            "Comparisons", "Swaps", "Writes", "Steps", "Execution Time"
        ]
        assert not {"elapsed_s", "wall_elapsed_s"} & viz._get_canvas_state()["metrics"].keys()
    finally:
        window.close()
