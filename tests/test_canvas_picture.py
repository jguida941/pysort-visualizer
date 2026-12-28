"""What the canvas paints, read from its picture."""

from __future__ import annotations

import math

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QColor
from PyQt6.QtTest import QTest

from app.core.base import VisualizationCanvas, VizConfig
from app.ui_compare.window import CompareWindow
from app.ui_single.window import SuiteWindow


@pytest.fixture
def make_window(qapp, tmp_path, monkeypatch):
    path = str(tmp_path / "settings.ini")
    windows = []

    def settings(*_args):
        return QSettings(path, QSettings.Format.IniFormat)

    monkeypatch.setattr("app.core.base.QSettings", settings)
    monkeypatch.setattr("app.ui_single.window.QSettings", settings)

    def make(values, algorithm="Bubble Sort"):
        window = SuiteWindow()
        window.resize(1100, 760)
        window.show()
        window.select_algorithm(algorithm)
        windows.append(window)
        window.viz.set_show_hud(False)
        window.viz.le_input.setText(",".join(map(str, values)))
        window.viz.act_play.trigger()
        window.viz.act_play.trigger()
        window.viz.act_to_start.trigger()
        window.viz.act_step_fwd.trigger()
        assert window.viz._initial_array == list(values) and window.viz.player_step_index() == 1
        return window.viz

    yield make
    for window in windows:
        window.close()


@pytest.fixture
def make_compare(qapp, tmp_path, monkeypatch):
    def settings(*_args):
        return QSettings(str(tmp_path / "compare.ini"), QSettings.Format.IniFormat)

    monkeypatch.setattr("app.core.base.QSettings", settings)
    monkeypatch.setattr("app.ui_compare.window.QSettings", settings)
    windows = []

    def make(values):
        window = CompareWindow()
        windows.append(window)
        window.resize(1000, 760)
        window.show()
        view = window.centralWidget()
        view.array_edit.setText(",".join(map(str, values)))
        view.step_forward_button.click()  # loads the array now
        view.step_back_button.click()
        for pane in (view.left_pane, view.right_pane):
            pane.set_hud_visible(False)
            assert pane.visualizer._initial_array == list(values)
        return view.left_pane, view.right_pane

    yield make
    for window in windows:
        window.close()


def picture(viz):
    return viz.canvas.grab().toImage()


def colours(image, step=1):
    return {
        image.pixelColor(x, y).name()
        for x in range(0, image.width(), step)
        for y in range(0, image.height(), step)
    }


def bars_in(image, background, fill):
    """Read the picture back: for each bar from left to right, its height and its filled columns.

    A new bar begins where the height of the painted column changes, or after a gap.
    """
    bars, previous = [], 0
    for x in range(image.width()):
        top = next(
            (y for y in range(image.height()) if image.pixelColor(x, y).name() != background), None
        )
        height = 0 if top is None else image.height() - top
        if height and height != previous:
            bars.append([height, 0])
        if height:
            bars[-1][1] += any(
                image.pixelColor(x, y).name() == fill
                for y in range(top, min(top + 9, image.height()))
            )
        previous = height
    return bars


def assert_shows(canvas, cfg, values):
    """Every value has a bar of its own, in order, at its height, inside the canvas."""
    image = canvas.grab().toImage()
    bars = bars_in(image, QColor(cfg.bg_color).name(), QColor(cfg.bar_color).name())
    assert len(bars) == len(values), f"{len(bars)} bars for {len(values)} values"
    ratio = image.devicePixelRatio()
    floor = cfg.padding_px * ratio
    scale = (max(height for height, _ in bars) - floor) / max(values)
    for value, (height, filled) in zip(values, bars, strict=True):
        assert abs(height - floor - value * scale) <= 1.5 * ratio, f"the bar of {value} is wrong"
        assert filled, f"the bar of {value} is hidden behind its outline"


def all_different(count):
    """Neighbours are far apart, so that no two bars can be taken for one."""
    step = next(s for s in range(count * 2 // 5 + 1, count) if math.gcd(s, count) == 1)
    return [(i * step) % count + 1 for i in range(count)]


@pytest.mark.parametrize("width", [360, 640, 1100])  # 360 is the smallest a canvas can be
@pytest.mark.parametrize("count", [5, 40, 119, 120, 140, 173, 200])
def test_every_value_has_its_own_bar(qapp, count, width):
    cfg, values = VizConfig(), all_different(count)
    state = {"array": values, "highlights": {}, "metrics": {}, "hud_visible": False}
    canvas = VisualizationCanvas(lambda: state, cfg)
    canvas.resize(width, 440)
    assert_shows(canvas, cfg, values)


def test_the_windows_show_every_value_of_a_large_input(make_window, make_compare):
    values = all_different(200)
    viz = make_window(values)
    viz.act_to_start.trigger()
    assert_shows(viz.canvas, viz.cfg, values)
    for pane in make_compare(values):
        assert_shows(pane.visualizer.canvas, pane.visualizer.cfg, values)


def test_values_are_painted_only_when_asked_for(make_window):
    viz = make_window([5, 2, 9, 1, 6, 3, 8, 4])
    assert not viz.show_values()
    text = QColor(viz.cfg.hud_color).name()
    assert text not in colours(picture(viz))
    viz.set_show_values(True)
    assert text in colours(picture(viz))


def test_the_canvas_keeps_its_size_during_a_run(make_window):
    viz = make_window([5, 2, 9, 1, 6])
    during = viz.canvas.size()
    viz.act_to_start.trigger()
    QTest.qWait(20)
    before = viz.canvas.size()
    viz.act_step_fwd.trigger()
    QTest.qWait(20)
    assert viz.canvas.size() == before == during


def contrast(first, second):
    def light(name):
        parts = [c / 255 for c in QColor(name).getRgb()[:3]]
        r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    high, low = sorted((light(first), light(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("theme", ["dark", "high-contrast"])
def test_the_figures_on_the_canvas_are_readable(make_window, theme):
    viz = make_window([5, 2, 9])
    viz.apply_theme(theme)
    viz.set_show_hud(True)
    image = picture(viz)
    ratio = image.devicePixelRatio()
    corner = image.pixelColor(int(6 * ratio), int(12 * ratio)).name()
    assert contrast(corner, viz.cfg.hud_color) >= 7


@pytest.mark.parametrize("values", [[-50, -2, 0, 30, 80], [-9, -5, -1], [80, -50, 0, -2, 30]])
def test_a_larger_value_has_a_taller_bar(qapp, values):
    state = {"array": values, "highlights": {}, "metrics": {}, "hud_visible": False}
    cfg = VizConfig()
    canvas = VisualizationCanvas(lambda: state, cfg)
    canvas.resize(800, 440)
    colours = QColor(cfg.bg_color).name(), QColor(cfg.bar_color).name()
    heights = [height - cfg.padding_px for height, _ in bars_in(canvas.grab().toImage(), *colours)]
    assert len(heights) == len(values) and max(heights) <= 440 - 2 * cfg.padding_px
    by_value = [height for _value, height in sorted(zip(values, heights, strict=True))]
    assert by_value == sorted(set(by_value)), "equal heights or a wrong order"
