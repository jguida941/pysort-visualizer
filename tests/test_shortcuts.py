"""The keys of the Compare window move both panes together."""

import pytest
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtTest import QTest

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


def positions(window):
    view = window.centralWidget()
    return view.left_pane.step_index(), view.right_pane.step_index()


@pytest.mark.parametrize("forward", [Qt.Key.Key_Right, Qt.Key.Key_Period, Qt.Key.Key_Greater])
@pytest.mark.parametrize("back", [Qt.Key.Key_Left, Qt.Key.Key_Comma, Qt.Key.Key_Less])
def test_the_step_keys(window, forward, back):
    QTest.keyClick(window, forward)
    QTest.keyClick(window, forward)
    assert positions(window) == (2, 2)
    QTest.keyClick(window, back)
    assert positions(window) == (1, 1)


def test_space_plays_and_pauses(window):
    controller = window.centralWidget()._controller
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert controller.is_running()
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert not controller.is_running()


def test_r_goes_back_to_the_start(window):
    QTest.keyClick(window, Qt.Key.Key_Right)
    QTest.keyClick(window, Qt.Key.Key_R)
    assert positions(window) == (0, 0)


def test_a_click_chooses_the_pane(window):
    for side in ("right", "left"):
        QTest.mouseClick(
            getattr(window.centralWidget(), f"{side}_pane").visualizer.canvas,
            Qt.MouseButton.LeftButton,
        )
        assert window._focused_pane == side
