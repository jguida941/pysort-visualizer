"""Isolated unit tests for the Wave 2 launcher home screen (slice S1.3).

These tests construct :class:`LauncherWindow` and :class:`SortingMarquee`
offscreen. They deliberately avoid importing the single/compare windows (those
are lazily imported inside the launch handlers), so the file is safe to run on
its own with ``QT_QPA_PLATFORM=offscreen``.
"""

from __future__ import annotations

from collections.abc import Generator

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QFrame, QWidget

from app.algos.registry import REGISTRY, load_all_algorithms
from app.app import LauncherWindow
from app.ui_shared.constants import APP_NAME, ORG_NAME
from app.ui_shared.design_system import get_theme
from app.ui_shared.marquee import SortingMarquee

load_all_algorithms()


@pytest.fixture(scope="session")
def qapp() -> Generator[QApplication, None, None]:
    instance = QApplication.instance()
    app = instance if isinstance(instance, QApplication) else QApplication([])
    yield app


@pytest.fixture()
def clean_settings() -> Generator[QSettings, None, None]:
    """Snapshot and restore the QSettings keys the launcher reads/writes."""
    settings = QSettings(ORG_NAME, APP_NAME)
    keys = ("ui/theme", "viz/last_input", "viz/preset")
    saved = {key: settings.value(key) for key in keys}
    yield settings
    for key, value in saved.items():
        if value is None:
            settings.remove(key)
        else:
            settings.setValue(key, value)
    settings.sync()


def test_two_mode_cards(qapp: QApplication, clean_settings: QSettings) -> None:
    launcher = LauncherWindow()
    cards = [
        frame for frame in launcher.findChildren(QFrame) if frame.objectName() == "modeCard"
    ]
    assert len(cards) == 2


def test_marquee_present_with_fixed_height(
    qapp: QApplication, clean_settings: QSettings
) -> None:
    launcher = LauncherWindow()
    marquees = launcher.findChildren(SortingMarquee)
    assert len(marquees) == 1
    marquee = marquees[0]
    assert isinstance(marquee, QWidget)
    assert marquee.minimumHeight() == 120
    assert marquee.maximumHeight() == 120

    launcher.show()
    qapp.processEvents()
    assert marquee.height() == 120
    launcher.hide()


def test_theme_toggle_writes_literal(qapp: QApplication, clean_settings: QSettings) -> None:
    settings = clean_settings
    settings.setValue("ui/theme", "dark")
    settings.sync()

    launcher = LauncherWindow()
    assert launcher._theme_literal == "dark"

    launcher._toggle_theme()
    assert settings.value("ui/theme") == "high-contrast"
    assert launcher._theme_literal == "high-contrast"
    assert launcher._theme.name == "paper"

    launcher._toggle_theme()
    assert settings.value("ui/theme") == "dark"
    assert launcher._theme_literal == "dark"
    assert launcher._theme.name == "midnight"


def test_resume_button_hidden_without_session(
    qapp: QApplication, clean_settings: QSettings
) -> None:
    settings = clean_settings
    settings.remove("viz/last_input")
    settings.remove("viz/preset")
    settings.sync()

    launcher = LauncherWindow()
    assert launcher._resume_button.isVisibleTo(launcher) is False


def test_resume_button_visible_with_session(
    qapp: QApplication, clean_settings: QSettings
) -> None:
    settings = clean_settings
    settings.setValue("viz/last_input", "5,3,1")
    settings.remove("viz/preset")
    settings.sync()

    launcher = LauncherWindow()
    assert launcher._resume_button.isVisibleTo(launcher) is True


def test_marquee_interpreter_sorts_small_array(qapp: QApplication) -> None:
    """The step interpreter applied to a working copy must fully sort it."""
    marquee = SortingMarquee(get_theme("midnight"))
    values = [7, 3, 9, 1, 5, 2, 8, 4, 6, 0]
    marquee._values = list(values)
    generator = REGISTRY["Insertion Sort"](list(values))
    for step in generator:
        marquee._apply_step(step)
    assert marquee._values == sorted(values)


def test_marquee_pipeline_sorts_seeded_values(qapp: QApplication) -> None:
    """Driving the marquee's own generator through _apply_step ends sorted."""
    marquee = SortingMarquee(get_theme("midnight"))
    initial = list(marquee._values)
    for step in marquee._generator:
        marquee._apply_step(step)
    assert marquee._values == sorted(initial)
    assert marquee._values == sorted(range(1, 41))


def test_marquee_interpreter_mirrors_base_every_step(qapp: QApplication) -> None:
    """Differential proof of step-accurate mirroring (Wave-2 review finding).

    ``AlgorithmVisualizerBase._apply_step`` is the authoritative step
    interpreter (exercised by the replay/determinism suites). The marquee's
    mini-interpreter must produce the identical array after EVERY step of the
    same stream — not merely a sorted final array.
    """
    from app.algos.registry import INFO
    from app.core.base import AlgorithmVisualizerBase, VizConfig

    values = [9, 1, 8, 2, 7, 3, 6, 4, 5, 5, 0]  # includes a duplicate
    info = INFO["Insertion Sort"]
    viz = AlgorithmVisualizerBase(info, REGISTRY[info.name], VizConfig())
    viz._array = list(values)

    marquee = SortingMarquee(get_theme("midnight"))
    marquee._values = list(values)

    for idx, step in enumerate(REGISTRY["Insertion Sort"](list(values))):
        viz._apply_step(step)
        marquee._apply_step(step)
        assert marquee._values == viz._array, (
            f"marquee diverged from base interpreter at step {idx} ({step.op})"
        )
    assert marquee._values == sorted(values)
