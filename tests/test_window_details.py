"""Small promises of the windows: the debug panel, the launcher, Compare's buttons and saved files."""

from __future__ import annotations

import csv

import pytest
from PyQt6.QtCore import QSettings, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QFileDialog, QLabel, QListWidget, QMessageBox

import app.app as launcher
from app.algos.quick import quick_sort
from app.ui_compare.window import CompareWindow
from app.ui_shared.debug_panel import DebugPanel
from app.ui_shared.design_system import MIDNIGHT, PAPER
from app.ui_shared.marquee import SortingMarquee
from app.ui_single.window import SuiteWindow


@pytest.fixture
def keep(qapp, tmp_path, monkeypatch):
    """Show windows on their own settings file and close them afterwards."""
    path = str(tmp_path / "settings.ini")
    windows = []

    def settings(*_args):
        return QSettings(path, QSettings.Format.IniFormat)

    for module in ("app.core.base", "app.ui_single.window", "app.ui_compare.window", "app.app"):
        monkeypatch.setattr(f"{module}.QSettings", settings)

    def show(window):
        windows.append(window)
        window.show()
        return window

    yield show
    for window in windows:
        window.close()


def until(condition, seconds=4.0):
    for _ in range(int(seconds * 100)):
        if condition():
            return True
        QTest.qWait(10)
    return bool(condition())


def finished_single(keep, values="5,2,9,1,6"):
    window = keep(SuiteWindow())
    viz = window.viz
    viz.le_input.setText(values)
    viz.act_play.trigger()
    viz.act_play.trigger()
    while viz.act_step_fwd.isEnabled() and viz.lbl_narration.text() != "Array sorted!":
        viz.act_step_fwd.trigger()
        QTest.qWait(1)
    return window, viz


def test_the_debug_panel_shows_the_state_and_the_recent_steps(keep):
    window = keep(SuiteWindow())
    viz = window.viz
    panel = DebugPanel(viz.pane)
    viz.le_input.setText("5,2,9,1,6")
    viz.act_play.trigger()
    viz.act_play.trigger()
    viz.act_step_fwd.trigger()
    steps = panel.findChild(QListWidget)
    assert steps.count() == viz.player_step_index()
    while viz.lbl_narration.text() != "Array sorted!":
        viz.act_step_fwd.trigger()
        QTest.qWait(1)
    shown = {label.text() for label in panel.findChildren(QLabel)}
    total = viz.player_step_index()
    assert f"{total}/{total}" in shown and "finished" in shown
    assert 0 < steps.count() <= 20 and "confirm" in steps.item(steps.count() - 1).text()


def test_the_strip_starts_again_once_when_hidden_during_its_pause(qapp, monkeypatch):
    monkeypatch.setattr("app.ui_shared.marquee._HOLD_MS", 200)
    strip = SortingMarquee(MIDNIGHT)
    clock = strip.findChild(QTimer)
    strip.show()
    starts = []
    fresh = strip._new_generator
    strip._new_generator = lambda: starts.append(1) or fresh()
    while clock.isActive():
        strip._tick()
    strip.hide()
    strip.show()
    QTest.qWait(900)
    assert len(starts) == 1, "a second shuffle interrupted the new run"
    strip.close()


def test_the_launcher_cards_follow_a_resize_during_their_animation(keep):
    def heights(resize_after_ms):
        window = keep(launcher.LauncherWindow())
        size = window.size()
        QTest.qWait(resize_after_ms)
        window.resize(size.width() + 160, size.height() + 140)
        QTest.qWait(1800)
        return [
            card.mapTo(window, card.rect().topLeft()).y()
            for card in (window._single_card, window._compare_card)
        ]

    at_rest = heights(1800)
    assert at_rest[0] == at_rest[1]
    assert heights(250) == heights(400) == at_rest


def test_compares_step_buttons_say_what_they_do(keep):
    view = keep(CompareWindow()).centralWidget()
    names = [b.toolTip() for b in (view.step_back_button, view.step_forward_button)]
    texts = [b.text() for b in (view.step_back_button, view.step_forward_button)]
    assert "back" in names[0].lower() and "forward" in names[1].lower()
    assert texts[0] != texts[1]


def test_replacing_a_benchmark_file_is_asked_once(keep, tmp_path, monkeypatch):
    view = keep(CompareWindow()).centralWidget()
    existing = tmp_path / "result.csv"
    existing.write_text("old")
    asked = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: asked.append(box.text()))
    monkeypatch.setattr(QFileDialog, "exec", lambda _d: QFileDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda _d: [str(existing)])
    assert view._prompt_benchmark_path() == existing
    assert asked == [], "the file dialog has asked already"


def save_from_compare(keep):
    view = keep(CompareWindow()).centralWidget()
    path = view._prompt_benchmark_path()
    if path is not None:
        path.write_text("new")


def save_from_single(keep, action):
    _window, viz = finished_single(keep)
    assert until(lambda: viz.btn_benchmark.isEnabled() and viz._collect_benchmark_rows())
    if action == "benchmark":
        viz.btn_benchmark.click()
    else:
        next(a for a in viz.tbtn_export.menu().actions() if "CSV" in a.text()).trigger()


@pytest.mark.parametrize("replace", [False, True], ids=["keep", "replace"])
@pytest.mark.parametrize("route", ["export", "benchmark", "compare"])
def test_a_name_without_its_ending_asks_before_it_replaces_a_file(
    keep, tmp_path, monkeypatch, route, replace
):
    existing = tmp_path / "report.csv"
    existing.write_text("old")
    typed = str(tmp_path / "report")
    asked = []
    buttons = QMessageBox.StandardButton

    def answer(box):
        asked.append(box.text())
        return buttons.Yes if replace else buttons.No

    monkeypatch.setattr(QMessageBox, "exec", answer)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (typed, ""))
    monkeypatch.setattr(QFileDialog, "exec", lambda _d: QFileDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda _d: [typed])
    if route == "compare":
        save_from_compare(keep)
    else:
        save_from_single(keep, route)
    assert len(asked) == 1 and "report.csv" in asked[0]
    assert (existing.read_text() != "old") == replace


def test_csv_positions_stay_apart_in_a_spreadsheet(keep, tmp_path, monkeypatch):
    _window, viz = finished_single(keep, ",".join(str(v) for v in range(12, 0, -1)))
    path = tmp_path / "steps.csv"
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", staticmethod(lambda *_a, **_k: (str(path), ""))
    )
    menu = viz.tbtn_export.menu()
    next(a for a in menu.actions() if "CSV" in a.text().upper()).trigger()
    with path.open(newline="") as handle:
        written = [row["indices"] for row in csv.DictReader(handle)]

    def as_read(text):
        try:
            return float(text)
        except ValueError:
            return text

    assert len({as_read(text) for text in written}) == len(set(written))
    assert [tuple(map(int, t.split())) for t in written] == [s.indices for s in viz._steps]


@pytest.mark.parametrize(
    "values",
    [[(i * 37) % 61 for i in range(60)], [4] * 30, list(range(20)), [2, 1], [3, 3, 1, 2, 3]],
)
def test_quick_sort_counts_every_comparison(values):
    made = []

    class Counted(int):
        def _note(self, other, answer):
            made.append(1)
            return answer

        def __lt__(self, other):
            return self._note(other, int(self) < int(other))

        def __le__(self, other):
            return self._note(other, int(self) <= int(other))

        def __gt__(self, other):
            return self._note(other, int(self) > int(other))

        def __ge__(self, other):
            return self._note(other, int(self) >= int(other))

        def __eq__(self, other):
            return self._note(other, int(self) == int(other))

        def __ne__(self, other):
            return self._note(other, int(self) != int(other))

        __hash__ = int.__hash__

    array = [Counted(v) for v in values]
    shown = sum(step.op == "compare" for step in quick_sort(array))
    assert shown == len(made)
    assert [int(v) for v in array] == sorted(values)


def contrast(one, other):
    def light(colour):
        parts = [
            c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
            for c in colour.getRgbF()[:3]
        ]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    low, high = sorted((light(QColor(one)), light(QColor(other))))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("name, theme", [("dark", MIDNIGHT), ("high-contrast", PAPER)])
def test_the_hint_in_compare_can_be_read(keep, qapp, name, theme):
    """4.5 to 1 is the usual minimum for small text."""
    before = qapp.styleSheet()
    settings = launcher.QSettings()
    settings.setValue("ui/theme", name)
    settings.sync()
    try:
        hint = keep(CompareWindow()).findChild(QLabel, "compare_hint")
        colour = hint.palette().color(hint.foregroundRole())
    finally:
        qapp.setStyleSheet(before)
    assert contrast(colour, theme.bg) >= 4.5, colour.name()
