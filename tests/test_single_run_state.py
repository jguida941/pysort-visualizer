"""Single Visualizer: what is on screen always belongs to one run.

Everything here goes through controls a user can reach.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QFileDialog, QMessageBox

from app.ui_single.window import SuiteWindow

SMALL = [5, 2, 9, 1, 6]
LONG = list(range(20, 0, -1))
SORTED_MESSAGE = "Array sorted!"


def text(values):
    return ",".join(str(v) for v in values)


def until(condition, seconds=5.0):
    for _ in range(int(seconds * 100)):
        if condition():
            return True
        QTest.qWait(10)
    return bool(condition())


@pytest.fixture
def make_window(qapp, tmp_path, monkeypatch):
    path = str(tmp_path / "settings.ini")
    windows = []

    def settings(*_args):
        return QSettings(path, QSettings.Format.IniFormat)

    monkeypatch.setattr("app.core.base.QSettings", settings)
    monkeypatch.setattr("app.ui_single.window.QSettings", settings)
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: pytest.fail(f"error shown: {a[-1]}"))

    def make(algorithm="Bubble Sort"):
        window = SuiteWindow()
        window.show()
        window.select_algorithm(algorithm)
        windows.append(window)
        return window.viz

    yield make
    for window in windows:
        window.viz.pane.pause()
        window.close()


def type_array(viz, values, *, wait=True):
    viz.le_input.setFocus()
    viz.le_input.selectAll()
    QTest.keyClicks(viz.le_input, text(values))
    if wait:
        assert until(lambda: viz._array == list(values)), "the typed array was not applied"


def press(viz, key):
    viz.window().activateWindow()
    viz.canvas.setFocus()
    QTest.keyClick(viz.canvas, key)


def step_to_end(viz, limit=2000):
    for _ in range(limit):
        before = viz.player_step_index()
        viz.act_step_fwd.trigger()
        if viz.player_step_index() == before:
            break
    assert until(lambda: viz.lbl_narration.text() != "Sort complete. Finalizing display…")


def finished(make_window):
    viz = make_window()
    type_array(viz, SMALL)
    step_to_end(viz)
    assert viz._array == sorted(SMALL) and viz.lbl_narration.text() == SORTED_MESSAGE
    return viz


def play_a_little(viz, values=LONG, steps=3):
    type_array(viz, values)
    viz.set_fps(60)
    viz.act_play.trigger()
    assert until(lambda: viz.player_step_index() >= steps)


def test_a_paused_run_continues_with_its_own_array(make_window):
    viz = make_window()
    play_a_little(viz)
    viz.act_play.trigger()
    assert not viz.pane.is_running
    step_to_end(viz)
    assert viz._array == sorted(LONG)


def test_a_new_array_after_a_pause_gets_its_own_steps(make_window):
    viz = make_window()
    play_a_little(viz)
    viz.act_play.trigger()
    viz.btn_random.click()
    shown = list(viz._array)
    step_to_end(viz)
    assert viz._array == sorted(shown), "the old run's steps were applied to the new array"


def test_an_array_started_before_the_delay_keeps_its_run(make_window):
    viz = make_window()
    viz.set_fps(20)
    type_array(viz, LONG, wait=False)
    viz.act_play.trigger()
    QTest.qWait(300)
    viz.act_play.trigger()
    reached = viz.player_step_index()
    assert reached > 0
    QTest.qWait(1600)
    assert viz.player_step_index() == reached, "the typing delay threw the run away"


def test_an_array_typed_while_paused_is_the_one_that_plays(make_window):
    viz = make_window()
    play_a_little(viz)
    viz.act_play.trigger()
    type_array(viz, [3, 1, 2], wait=False)
    viz.act_play.trigger()
    assert sorted(viz._array) == [1, 2, 3], "Play went on with the array that was replaced"


@pytest.mark.parametrize("replace", ["generate", "type"])
def test_the_sorted_message_leaves_with_its_array(make_window, replace):
    viz = finished(make_window)
    if replace == "generate":
        viz.btn_random.click()
    else:
        type_array(viz, [3, 1, 2])
    assert viz.lbl_narration.text() != SORTED_MESSAGE


def test_a_sort_that_does_not_sort_is_not_called_sorted(make_window):
    viz = make_window()
    right = viz.algo_func
    viz.algo_func = lambda values: iter(list(right(values))[:2])
    type_array(viz, SMALL)
    step_to_end(viz)
    QTest.qWait(300)
    assert viz._array != sorted(SMALL)
    assert viz.lbl_narration.text() != SORTED_MESSAGE


def test_controls_are_available_after_a_single_step(make_window):
    viz = make_window()
    type_array(viz, SMALL)
    assert not viz.act_step_back.isEnabled()
    viz.act_step_fwd.trigger()
    assert (
        viz.act_step_back.isEnabled() and viz.sld_scrub.isEnabled() and viz.tbtn_export.isEnabled()
    )


@pytest.mark.parametrize("route", ["list", "arrow"])
def test_controls_show_that_a_jump_stopped_the_run(make_window, route):
    viz = make_window()
    play_a_little(viz, steps=6)
    if route == "list":
        viz.lst_steps.itemActivated.emit(viz.lst_steps.item(0))
    else:
        press(viz, Qt.Key.Key_Right)
    assert not viz.pane.is_running
    assert not viz.act_play.isChecked(), "the button still says that the run is playing"
    assert viz.le_input.isEnabled()


def test_a_finished_run_looks_finished_again_after_moving_the_timeline(make_window):
    viz = finished(make_window)
    viz.sld_scrub.setValue(3)
    assert viz.lbl_narration.text() != SORTED_MESSAGE
    viz.sld_scrub.setValue(viz.sld_scrub.maximum())
    assert viz.lbl_narration.text() == SORTED_MESSAGE
    assert len(viz._confirm_indices) == len(SMALL)


def test_play_after_going_back_goes_on_in_the_same_run(make_window):
    viz = finished(make_window)
    steps = viz.player_step_index()
    before = viz.get_last_run_benchmark_row()
    viz.set_fps(60)
    viz.sld_scrub.setValue(steps - 4)
    viz.act_play.trigger()
    assert viz.player_step_index() >= steps - 4
    assert until(lambda: viz.lbl_narration.text() == SORTED_MESSAGE)
    assert viz.player_step_index() == steps
    assert viz.get_last_run_benchmark_row() == before


def test_play_at_the_end_starts_a_new_run(make_window):
    viz = finished(make_window)
    first = viz._benchmark_last_snapshot["run"]
    viz.set_fps(60)
    viz.act_play.trigger()
    assert viz.player_step_index() <= 1 and viz._initial_array == SMALL
    assert until(lambda: viz.lbl_narration.text() == SORTED_MESSAGE)
    assert viz._benchmark_last_snapshot["run"] == first + 1


def test_going_back_shows_what_was_there(make_window):
    viz = make_window("Quick Sort")
    type_array(viz, [(i * 37) % 41 for i in range(41)])

    def look():
        canvas = viz._get_canvas_state()
        return list(canvas["array"]), dict(canvas["highlights"]), viz.lbl_narration.text()

    live = {}
    for index in range(1, 260):
        viz.act_step_fwd.trigger()
        if index in (1, 150, 199, 200, 201, 230):
            live[index] = look()
    for index, expected in live.items():
        viz.sld_scrub.setValue(index)
        assert look() == expected, f"step {index} differs from the first time"


def test_the_steps_list_does_not_change_when_the_timeline_moves(make_window):
    viz = finished(make_window)

    def rows():
        return [viz.lst_steps.item(i).text() for i in range(viz.lst_steps.count())]

    before = rows()
    assert before
    viz.sld_scrub.setValue(3)
    viz.sld_scrub.setValue(viz.sld_scrub.maximum())
    assert rows() == before


def export(viz, monkeypatch, path, suffix, during=lambda: None):
    def dialog(*_args, **_kwargs):
        during()
        return str(path), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(dialog))
    menu = viz.tbtn_export.menu()
    action = next(a for a in menu.actions() if suffix.upper() in a.text().upper())
    action.trigger()


def test_an_export_holds_the_run_that_was_on_screen(make_window, monkeypatch, tmp_path):
    viz = finished(make_window)
    steps = viz.player_step_index()
    type_array(viz, [8, 7, 3], wait=False)
    path = tmp_path / "run.json"
    export(viz, monkeypatch, path, "json", during=lambda: QTest.qWait(1700))
    data = json.loads(path.read_text())
    assert data["initial"] == SMALL and len(data["steps"]) == steps


def test_a_gif_export_leaves_the_screen_alone(make_window, monkeypatch, tmp_path):
    viz = finished(make_window)

    def look():
        return viz.lbl_narration.text(), tuple(viz._confirm_indices), viz.player_step_index()

    before = look()
    export(viz, monkeypatch, tmp_path / "run.gif", "gif")
    assert (tmp_path / "run.gif").stat().st_size > 0
    assert look() == before


def test_the_saved_speed_and_array_come_back(make_window):
    first = make_window()
    type_array(first, [5, 2, 9])
    first.spn_fps.setValue(11)
    again = make_window()
    assert again.spn_fps.value() == again.pane.visual_fps == 11
    assert again._array == [5, 2, 9] and again.act_step_fwd.isEnabled()


@pytest.mark.parametrize("typed, expected", [("5,2,9", [5, 2, 9]), ("4,x", [9, 8, 7])])
def test_the_last_array_that_was_typed_comes_back(make_window, typed, expected):
    """Text that is not an array does not take its place."""
    viz = make_window()
    for text in ("9,8,7", typed):
        viz.le_input.selectAll()
        QTest.keyClicks(viz.le_input, text)
        QTest.keyClick(viz.le_input, Qt.Key.Key_Return)
    assert make_window()._initial_array == expected


def test_bad_text_is_explained_on_every_route(make_window, monkeypatch):
    viz = make_window()
    shown = []
    monkeypatch.setattr(
        QMessageBox, "critical", lambda *a: shown.append(SimpleNamespace(text=a[-1]))
    )
    routes = {
        "play": viz.act_play.trigger,
        "step": viz.act_step_fwd.trigger,
        "space": lambda: press(viz, Qt.Key.Key_Space),
    }
    for name, start in routes.items():
        type_array(viz, [len(name), 2, 9])
        QTest.keyClicks(viz.le_input, "x")
        start()
        assert len(shown) == 1 and "unexpected" not in shown.pop().text, name


def test_spaces_do_not_join_numbers(make_window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", lambda *_args: None)
    viz = make_window()
    viz.le_input.setFocus()
    QTest.keyClicks(viz.le_input, "5 2 9")
    viz.act_play.trigger()
    assert viz._array != [529]


ROUTES = ("direct", "rewound by Step back", "rewound on the timeline", "rewound from the end")


def reach_step_three(viz, route):
    """Show step 3 of the same run. Only ``direct`` has no recorded steps after it."""
    type_array(viz, [5, 2, 9, 1, 6])
    for _ in range({"direct": 3, "rewound by Step back": 4}.get(route, 6)):
        viz.act_step_fwd.trigger()
    if route == "rewound by Step back":
        viz.act_step_back.trigger()
    elif route == "rewound on the timeline":
        viz.sld_scrub.setValue(3)
    elif route == "rewound from the end":
        step_to_end(viz)
        viz.sld_scrub.setValue(3)
    assert viz.player_step_index() == 3


@pytest.mark.parametrize("route", ROUTES)
def test_step_uses_a_typed_array_however_the_step_on_screen_was_reached(make_window, route):
    viz = make_window()
    reach_step_three(viz, route)
    type_array(viz, [4, 3, 2, 1], wait=False)
    viz.act_step_fwd.trigger()
    assert viz._initial_array == [4, 3, 2, 1]
    assert viz.player_step_index() == 1
    assert viz._steps[0].op == "compare" and viz._array == [4, 3, 2, 1]


@pytest.mark.parametrize("route", ROUTES)
def test_step_explains_bad_text_however_the_step_on_screen_was_reached(
    make_window, monkeypatch, route
):
    viz = make_window()
    reach_step_three(viz, route)
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[-1]))
    type_array(viz, [4], wait=False)
    QTest.keyClicks(viz.le_input, ",x")
    viz.act_step_fwd.trigger()
    assert len(shown) == 1 and "unexpected" not in shown[0]
    assert viz.player_step_index() == 3 and viz._initial_array == [5, 2, 9, 1, 6]


@pytest.mark.parametrize("route", ROUTES)
def test_step_without_an_edit_goes_on_in_the_same_run(make_window, route):
    viz = make_window()
    reach_step_three(viz, route)
    steps = list(viz._steps)
    viz.act_step_fwd.trigger()
    assert viz.player_step_index() == 4
    assert viz._initial_array == [5, 2, 9, 1, 6] and viz._steps[: len(steps)] == steps


def test_a_new_array_at_the_end_of_a_run_is_used_by_step(make_window):
    viz = make_window()
    type_array(viz, [2, 1])
    step_to_end(viz)
    type_array(viz, [4, 3, 2, 1], wait=False)
    viz.act_step_fwd.trigger()
    assert viz._initial_array == [4, 3, 2, 1] and viz.player_step_index() == 1


def test_the_arrow_key_completes_a_run_with_green_bars(make_window):
    viz = make_window()
    type_array(viz, [3, 1, 2])
    for _ in range(50):
        press(viz, Qt.Key.Key_Right)
    assert until(lambda: viz.lbl_narration.text() == SORTED_MESSAGE)
    row = viz.canvas.height() - viz.cfg.padding_px - 4
    green = QColor(viz.cfg.confirm_color).name()

    def painted():
        image = viz.canvas.grab().toImage()
        return {image.pixelColor(x, row).name() for x in range(image.width())}

    assert until(lambda: green in painted() and QColor(viz.cfg.bar_color).name() not in painted())
    # Stepping past the end changes nothing.
    steps = list(viz._steps)
    press(viz, Qt.Key.Key_Right)
    assert viz._array == [1, 2, 3] and viz._steps == steps
    assert viz.player_step_index() == len(steps) and viz.lbl_narration.text() == SORTED_MESSAGE


@pytest.fixture(params=["finished", "rewound and finished again"])
def finished_or_replayed(request, make_window, monkeypatch):
    viz = finished(make_window)
    if request.param != "finished":
        viz.sld_scrub.setValue(2)
        step_to_end(viz)
        assert until(lambda: viz.lbl_narration.text() == SORTED_MESSAGE)
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[-1]))
    return viz, shown


def test_step_at_the_end_of_a_run_explains_bad_text(finished_or_replayed):
    viz, shown = finished_or_replayed
    before = (list(viz._array), viz.player_step_index(), viz._run.number, viz._run.record)
    QTest.keyClicks(viz.le_input, ",x")
    viz.act_step_fwd.trigger()
    assert len(shown) == 1 and "unexpected" not in shown[0]
    assert (list(viz._array), viz.player_step_index(), viz._run.number, viz._run.record) == before


def test_step_at_the_end_of_a_run_changes_nothing_without_an_edit(finished_or_replayed):
    viz, shown = finished_or_replayed
    before = (list(viz._array), viz.player_step_index(), viz._run.number, viz._run.record)
    log = viz.txt_log.toPlainText()
    for _ in range(3):
        viz.act_step_fwd.trigger()
    assert (list(viz._array), viz.player_step_index(), viz._run.number, viz._run.record) == before
    assert viz.lbl_narration.text() == SORTED_MESSAGE and shown == []
    assert viz.txt_log.toPlainText() == log


def test_a_blank_seed_gives_a_new_array_each_time(make_window):
    viz = make_window()
    viz.le_seed.clear()
    seen = []
    for _ in range(3):
        viz.btn_random.click()
        assert viz.le_seed.text() == str(viz._current_seed), "the seed in use is shown"
        seen.append(list(viz._initial_array))
    assert seen[0] != seen[1] != seen[2]


@pytest.mark.parametrize("way", ["another seed", "the seed that is shown"])
def test_a_seed_that_was_entered_repeats_its_array(make_window, way):
    viz = make_window()
    viz.btn_random.click()
    shown, first = viz.le_seed.text(), list(viz._initial_array)
    viz.le_seed.selectAll()
    QTest.keyClicks(viz.le_seed, "77" if way == "another seed" else shown)
    seen = []
    for _ in range(3):
        viz.btn_random.click()
        seen.append(list(viz._initial_array))
    assert seen[0] == seen[1] == seen[2]
    assert (seen[0] == first) == (way != "another seed")


def test_the_last_generated_array_comes_back_once_after_a_restart(make_window):
    viz = make_window()
    viz.le_seed.clear()
    viz.btn_random.click()
    last = list(viz._initial_array)
    again = make_window()
    again.act_play.trigger()
    again.act_play.trigger()
    assert again._initial_array == last
    again.btn_random.click()
    assert again._initial_array != last, "a blank seed stays automatic after a restart"


def test_a_negative_seed_is_refused(make_window, monkeypatch):
    """Python would treat -5 as 5. Compare refuses it too."""
    shown = []
    viz = make_window()
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[-1]))
    viz.le_seed.setText("-5")
    viz.btn_random.click()
    assert shown == ["Seed must be non-negative"] and viz._initial_array == []


def test_going_to_the_start_is_not_called_a_reset(make_window):
    """It moves along the timeline, so the run keeps its measurement."""
    viz = finished(make_window)
    assert until(lambda: viz._run.record is not None)
    record = viz._run.record
    viz.act_to_start.trigger()
    assert viz.player_step_index() == 0 and viz._run.record is record
    assert "reset" not in viz.act_to_start.toolTip().lower()
