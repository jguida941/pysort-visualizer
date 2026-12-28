"""Compare shows the measured time of each pane."""

import pytest
from PyQt6.QtCore import QSettings

from app.ui_compare.window import CompareWindow


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    def settings(*_args):
        return QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)

    monkeypatch.setattr("app.core.base.QSettings", settings)
    monkeypatch.setattr("app.ui_compare.window.QSettings", settings)
    window = CompareWindow()
    window.show()
    window.centralWidget().array_edit.setText("4,3,2,1")
    window.setFocus()
    yield window
    window.close()


def test_each_pane_shows_its_execution_time(window):
    view = window.centralWidget()
    for pane in (view.left_pane, view.right_pane):
        chip = pane.visualizer.chip_cpu
        assert chip.isVisible() and "Execution Time" in chip.text()
