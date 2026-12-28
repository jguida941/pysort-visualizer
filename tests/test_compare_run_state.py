"""Compare Mode: both panes always show the same array, under its true name."""

from __future__ import annotations

import random
from itertools import islice

import pytest
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QMessageBox

from app.algos.registry import REGISTRY
from app.presets import generate_dataset
from app.ui_compare.window import CompareWindow

LONG = list(range(20, 0, -1))
SAVED = {"viz/fps": 11, "viz/seed": 999, "viz/preset": "reverse_sorted", "viz/last_input": "7,3,1"}


def until(condition, seconds=5.0):
    for _ in range(int(seconds * 100)):
        if condition():
            return True
        QTest.qWait(10)
    return bool(condition())


@pytest.fixture
def errors(monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[-1]))
    return shown


@pytest.fixture
def window(qapp, tmp_path, monkeypatch, errors):
    path = str(tmp_path / "settings.ini")

    def settings(*_args):
        return QSettings(path, QSettings.Format.IniFormat)

    monkeypatch.setattr("app.core.base.QSettings", settings)
    monkeypatch.setattr("app.ui_compare.window.QSettings", settings)
    for key, value in SAVED.items():
        settings().setValue(key, value)
    window = CompareWindow()
    window.saved = lambda: {key: settings().value(key) for key in SAVED}
    window.show()
    view = window.centralWidget()
    choose(view.left_combo, "Bubble Sort")
    choose(view.right_combo, "Selection Sort")
    view.fps_spin.setValue(60)
    yield window
    view.controller.left.pause()
    view.controller.right.pause()
    window.close()


@pytest.fixture
def view(window):
    return window.centralWidget()


def choose(combo, value):
    combo.setCurrentIndex(combo.findData(value))


def panes(view):
    return view.left_pane.visualizer, view.right_pane.visualizer


def inputs(view):
    return [list(p._initial_array) for p in panes(view)]


def running(view):
    return [p.pane.is_running for p in panes(view)]


def steps(view):
    return [p.player_step_index() for p in panes(view)]


def labels(view):
    return [(p._current_preset, p._current_seed) for p in panes(view)]


def type_array(view, values):
    view.array_edit.setFocus()
    view.array_edit.selectAll()
    QTest.keyClicks(view.array_edit, ",".join(map(str, values)))


def start(view, values=LONG):
    type_array(view, values)
    view.start_button.click()
    assert until(lambda: min(steps(view)) >= 3)


def test_start_and_pause_move_both_panes(view):
    start(view)
    assert running(view) == [True, True] and inputs(view) == [LONG, LONG]
    view.pause_button.click()
    assert running(view) == [False, False]
    view.pause_button.click()
    assert running(view) == [True, True]


@pytest.mark.parametrize("single_input", ["7,3,1", ""])
def test_pause_as_the_first_click_gives_both_panes_one_array(window, view, single_input):
    view._settings.setValue("viz/last_input", single_input)
    view._settings.sync()
    choose(view.left_combo, "Quick Sort")
    choose(view.right_combo, "Merge Sort")
    view.pause_button.click()
    left, right = inputs(view)
    assert left and left == right
    assert left != [7, 3, 1], "that is the array saved by the Single Visualizer"


def test_pause_uses_the_array_that_was_just_typed(view):
    start(view)
    view.pause_button.click()
    type_array(view, [3, 1, 2])
    view.pause_button.click()
    assert inputs(view) == [[3, 1, 2], [3, 1, 2]]


def own_steps(name, values, count):
    """The first steps of the sort called ``name``, taken from the registry."""
    return list(islice(REGISTRY[name](list(values)), count))


@pytest.mark.parametrize("chosen", ["Heap Sort", "Merge Sort"])
@pytest.mark.parametrize("side", [0, 1])
def test_a_sort_chosen_during_a_run_is_the_sort_that_runs(view, side, chosen):
    names = ["Bubble Sort", "Selection Sort"]
    start(view)
    choose((view.left_combo, view.right_combo)[side], chosen)
    names[side] = chosen
    assert inputs(view) == [LONG, LONG]
    assert (running(view), steps(view)) == ([False, False], [0, 0]), "one new comparison"

    view.start_button.click()
    assert until(lambda: min(steps(view)) >= 8)
    view.pause_button.click()
    assert running(view) == [False, False], "Pause did not stop both panes"

    for name, pane, state in zip(names, panes(view), (view._left, view._right), strict=True):
        shown = pane.player_step_index()
        assert pane._steps[:shown] == own_steps(name, LONG, shown), f"{name} was chosen"
        assert state.title_label.text() == name


def test_the_data_fields_are_locked_during_a_run(view):
    fields = (view.array_edit, view.preset_combo, view.seed_edit, view.generate_button)
    start(view)
    assert not any(field.isEnabled() for field in fields)
    QTest.keyClicks(view.seed_edit, "77")
    QTest.keyClicks(view.array_edit, "1")
    QTest.qWait(1700)
    assert running(view) == [True, True] and inputs(view) == [LONG, LONG]
    view.pause_button.click()
    assert all(field.isEnabled() for field in fields)


def test_step_back_is_offered_when_a_pane_can_go_back(view):
    type_array(view, LONG)
    assert not view.step_back_button.isEnabled()
    view.step_forward_button.click()
    assert view.step_back_button.isEnabled()
    view.step_back_button.click()
    assert steps(view) == [0, 0] and not view.step_back_button.isEnabled()
    view.step_forward_button.click()
    view.reset_button.click()
    assert not view.step_back_button.isEnabled()


def test_a_new_window_offers_no_step_back(window):
    window.centralWidget()._settings.clear()  # nothing saved, as on the first start
    again = CompareWindow()
    assert not again.centralWidget().step_back_button.isEnabled()
    again.close()


def test_a_newly_chosen_sort_shows_the_values_too(view):
    view.show_values_check.click()
    choose(view.left_combo, "Heap Sort")
    assert [pane.show_values() for pane in panes(view)] == [True, True]


def test_pause_when_one_pane_has_finished(view):
    choose(view.right_combo, "Counting Sort")
    type_array(view, LONG)
    view.start_button.click()
    assert until(lambda: running(view) == [True, False], 15)
    done = steps(view)[1]
    for expected in ([False, False], [True, False], [False, False]):
        view.pause_button.click()
        assert running(view) == expected
    assert steps(view)[1] == done


def go_to_step(view, side, number):
    """Double-click a recorded step in Details, Steps."""
    state = (view._left, view._right)[side]
    if not state.details_button.isChecked():
        state.details_button.click()
    viz = state.visualizer
    viz.inspector.setCurrentWidget(viz.lst_steps)
    item = viz.lst_steps.item(number)
    viz.lst_steps.scrollToItem(item)
    place = viz.lst_steps.visualItemRect(item).center()
    for click in (QTest.mouseClick, QTest.mouseDClick):
        click(viz.lst_steps.viewport(), Qt.MouseButton.LeftButton, pos=place)


@pytest.mark.parametrize("control", ["Pause", "Space"])
@pytest.mark.parametrize("side", [0, 1])
def test_one_press_moves_both_panes_after_a_jump_in_one(window, view, side, control):
    def press():
        if control == "Pause":
            view.pause_button.click()
        else:
            QTest.keyClick(window, Qt.Key.Key_Space)

    start(view)
    go_to_step(view, side, 1)
    assert running(view)[side] is False and running(view)[1 - side] is True
    for expected in (False, True, False):
        press()
        assert running(view) == [expected, expected]
    assert inputs(view) == [LONG, LONG] and min(steps(view)) > 0


def test_the_keys_work_after_a_click_on_a_button(window, view):
    """A click leaves the focus alone, as on the toolbar of the Single Visualizer."""
    window.activateWindow()
    start(view)
    QTest.mouseClick(view.pause_button, Qt.MouseButton.LeftButton)
    QTest.mouseClick(view.start_button, Qt.MouseButton.LeftButton)
    assert running(view) == [True, True] and not view.start_button.hasFocus()
    QTest.keyClick(window.focusWidget() or window, Qt.Key.Key_Space)
    assert running(view) == [False, False]
    assert view.start_button.focusPolicy() & Qt.FocusPolicy.TabFocus, "the keyboard reaches it"


def test_a_blank_seed_gives_a_new_array_each_time(view):
    view.seed_edit.clear()
    seen = []
    for _ in range(3):
        view.generate_button.click()
        assert view.seed_edit.text() == str(labels(view)[0][1]), "the seed in use is shown"
        seen.append(inputs(view)[0])
    assert seen[0] != seen[1] != seen[2]
    view.seed_edit.selectAll()
    QTest.keyClicks(view.seed_edit, "77")
    for _ in range(2):
        view.generate_button.click()
        assert labels(view) == [("random", 77)] * 2


def after_a_restart(qapp):
    """The array that a new window starts with."""
    window = CompareWindow()
    view = window.centralWidget()
    view.start_button.click()
    view.pause_button.click()
    seen = inputs(view)
    window.close()
    return seen


def test_the_last_generated_array_comes_back_in_a_new_window(qapp, view):
    for preset, seed in (("few_unique", "42"), ("reverse_sorted", "7")):
        choose(view.preset_combo, preset)
        view.seed_edit.setText(seed)
        view.generate_button.click()
        assert after_a_restart(qapp) == inputs(view)


@pytest.mark.parametrize("seed", ["4x", "-4"])
@pytest.mark.parametrize("button", ["generate_button", "start_button"])
def test_a_refused_seed_saves_nothing(qapp, view, errors, seed, button):
    """Half of a refused request would be saved, and the array on screen could not come back."""
    choose(view.preset_combo, "few_unique")
    view.seed_edit.setText("42")
    view.generate_button.click()
    shown = inputs(view)
    choose(view.preset_combo, "reverse_sorted")
    view.seed_edit.setText(seed)
    getattr(view, button).click()
    assert len(errors) == 1 and inputs(view) == shown
    assert after_a_restart(qapp) == shown


def test_space_pauses_a_run_whatever_the_fields_say(window, view):
    start(view)
    reached = steps(view)
    view.seed_edit.setText("77")
    window.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert running(view) == [False, False]
    assert all(now >= then for now, then in zip(steps(view), reached, strict=True))


@pytest.mark.parametrize("side", [0, 1])
def test_the_saved_sorts_are_the_ones_that_run(window, view, side):
    combo = (view.left_combo, view.right_combo)[side]
    choose(combo, "Heap Sort")
    choose(combo, combo.itemData(0))
    window.close()
    again = CompareWindow()
    view = again.centralWidget()
    combo, pane = (view.left_combo, view.right_combo)[side], panes(view)[side]
    assert combo.currentData() == combo.itemData(0) == pane.title
    view.array_edit.setText("5,2,9,1,6")
    view.step_forward_button.click()
    assert pane._steps == list(islice(REGISTRY[combo.currentData()]([5, 2, 9, 1, 6]), 1))
    again.close()


def test_the_last_edited_field_decides_what_runs(view):
    view.array_edit.setText("5,2,9")
    view.step_forward_button.click()
    choose(view.preset_combo, "few_unique")
    view.array_edit.clear()
    QTest.keyClicks(view.array_edit, "5,2,9")
    view.step_forward_button.click()
    assert inputs(view) == [[5, 2, 9]] * 2


def test_labels_name_the_array_on_screen(view):
    view.seed_edit.setText("5")
    view.generate_button.click()
    generated = inputs(view)[0]
    assert labels(view) == [("random", 5), ("random", 5)]
    choose(view.left_combo, "Heap Sort")
    assert labels(view) == [("random", 5), ("random", 5)] and inputs(view)[0] == generated
    type_array(view, [3, 1, 2])
    view.start_button.click()
    assert labels(view) == [("custom", None), ("custom", None)]


@pytest.mark.parametrize("wait", [True, False])
def test_a_preset_chosen_after_generate_is_used(view, wait):
    view.seed_edit.setText("5")
    view.generate_button.click()
    choose(view.preset_combo, "sorted")
    if wait:
        QTest.qWait(1700)
    else:
        view.start_button.click()
    expected = generate_dataset("sorted", 32, 1, 200, random.Random(5))
    assert inputs(view) == [expected, expected]
    assert labels(view) == [("sorted", 5), ("sorted", 5)]


def test_an_undone_edit_keeps_the_run(view):
    start(view)
    view.pause_button.click()
    reached = steps(view)
    view.array_edit.setFocus()
    QTest.keyClick(view.array_edit, Qt.Key.Key_End)
    QTest.keyClicks(view.array_edit, "7")
    QTest.keyClick(view.array_edit, Qt.Key.Key_Backspace)
    QTest.qWait(1700)
    assert steps(view) == reached


def test_a_closed_window_ignores_an_unfinished_edit(window, view, errors):
    view.seed_edit.setText("12a")
    window.close()
    QTest.qWait(1700)
    assert errors == []


def test_compare_leaves_the_settings_of_single_alone(window, view):
    before = window.saved()
    view.generate_button.click()
    view.show_values_check.click()
    view.start_button.click()
    view.fps_spin.setValue(33)
    assert window.saved() == before


@pytest.mark.parametrize("typed", ["4,3,x", ",".join(["1"] * 201)])
@pytest.mark.parametrize("button", ["start_button", "step_forward_button"])
def test_bad_text_is_explained_and_nothing_starts(view, errors, typed, button):
    view.array_edit.setText(typed)
    getattr(view, button).click()
    assert len(errors) == 1 and "unexpected" not in errors[0]
    assert running(view) == [False, False] and steps(view) == [0, 0]


def test_a_damaged_saved_number_does_not_stop_the_window(qapp, window, monkeypatch):
    settings = window.centralWidget()._settings
    settings.setValue("compare/fps", "fast")
    settings.sync()
    again = CompareWindow()
    assert again.centralWidget().fps_spin.value() == 24
    again.close()
