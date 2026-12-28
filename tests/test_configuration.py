"""Settings from the environment work, and a bad value never stops the app."""

from __future__ import annotations

import pytest
from PyQt6.QtCore import QSettings

from app.core.base import VizConfig
from app.ui_compare.window import CompareWindow
from app.ui_single.window import SuiteWindow


@pytest.fixture
def settings(qapp, tmp_path, monkeypatch):
    path = str(tmp_path / "settings.ini")

    def make(*_args):
        return QSettings(path, QSettings.Format.IniFormat)

    for module in ("core.base", "ui_single.window", "ui_compare.window"):
        monkeypatch.setattr(f"app.{module}.QSettings", make)
    return make


def test_a_chosen_bar_colour_survives_the_theme(settings, monkeypatch):
    monkeypatch.setenv("SORT_VIZ_BAR_COLOR", "#123456")
    window = SuiteWindow()
    assert window.viz.cfg.bar_color == "#123456"
    window.viz.apply_theme("high-contrast")
    assert window.viz.cfg.bar_color == "#123456"
    assert window.viz.cfg.swap_color != VizConfig().swap_color, "the other colours follow"
    window.close()


@pytest.mark.parametrize(
    ("name", "value"),
    [("DEFAULT_N", "abc"), ("CHECKPOINT_STRIDE", "0"), ("FPS_MAX", "-5"), ("MAX_N", "0")],
)
def test_a_bad_value_is_reported_and_left_out(settings, monkeypatch, caplog, name, value):
    monkeypatch.setenv(f"SORT_VIZ_{name}", value)
    config = VizConfig.from_settings(settings())
    assert getattr(config, name.lower()) == getattr(VizConfig(), name.lower())
    assert f"SORT_VIZ_{name}" in caplog.text


def test_a_good_value_is_used(settings, monkeypatch):
    monkeypatch.setenv("SORT_VIZ_DEFAULT_N", "12")
    assert VizConfig.from_settings(settings()).default_n == 12


def test_compare_keeps_to_the_configured_speed(settings, monkeypatch):
    monkeypatch.setenv("SORT_VIZ_FPS_MAX", "30")
    window = CompareWindow()
    view = window.centralWidget()
    view.fps_spin.setValue(60)
    assert view.fps_spin.value() == view.fps_slider.maximum() == 30
    assert view.left_pane.visual_fps == 30
    window.close()
