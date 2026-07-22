from __future__ import annotations

from collections.abc import Generator

import pytest
from PyQt6.QtCore import QSettings

from app.core.compare import CompareView
from app.ui_shared.constants import APP_NAME, ORG_NAME


@pytest.fixture(autouse=True)
def _isolated_compare_settings() -> Generator[None, None, None]:
    """Seed the persisted pane-details state to the boot default and restore.

    CompareView restores compare/<slot>/hud_visible from the REAL QSettings at
    construction — without isolation this file's boot-time assertions depend on
    whatever the developer last clicked in the live app (found the hard way:
    the user opened Details, the key persisted 0, and the test went red with
    zero code changes)."""
    settings = QSettings(ORG_NAME, APP_NAME)
    keys = ("compare/left/hud_visible", "compare/right/hud_visible")
    saved = {key: settings.value(key) for key in keys}
    for key in keys:
        settings.setValue(key, 1)
    settings.sync()
    yield
    for key, value in saved.items():
        if value is None:
            settings.remove(key)
        else:
            settings.setValue(key, value)
    settings.sync()


def test_compare_manual_step_advances(qapp):  # noqa: F811
    view = CompareView()
    dataset = [5, 3, 1]
    view.prepare_dataset(dataset)
    left_pane = view.left_pane
    right_pane = view.right_pane
    assert left_pane is not None and right_pane is not None

    left_before = left_pane.step_index()
    right_before = right_pane.step_index()
    view.controller.step_forward()
    qapp.processEvents()
    assert left_pane.step_index() > left_before
    assert right_pane.step_index() > right_before


def test_compare_details_toggle_hides_hud(qapp):  # noqa: F811
    view = CompareView()
    view.prepare_dataset([4, 1, 3])
    left_pane = view.left_pane
    assert left_pane is not None

    assert left_pane.hud_visible() is True
    view.toggle_details_for_side("left", True)
    qapp.processEvents()
    assert left_pane.details_visible() is True
    assert left_pane.hud_visible() is False
    view.toggle_details_for_side("left", False)
    qapp.processEvents()
    assert left_pane.details_visible() is False
    assert left_pane.hud_visible() is True
