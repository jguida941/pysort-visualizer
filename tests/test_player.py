from __future__ import annotations

import pytest
from PyQt6.QtCore import QTimer
from PyQt6.QtTest import QSignalSpy

from app.core.player import Player


def _build_player(state: dict[str, int], total: int = 3) -> Player:
    def step_forward() -> bool:
        if state["idx"] < total:
            state["idx"] += 1
            return True
        return False

    def step_back() -> bool:
        if state["idx"] > 0:
            state["idx"] -= 1
            return True
        return False

    def on_finished() -> None:
        state["finished"] += 1

    player = Player(
        step_forward=step_forward,
        step_back=step_back,
        step_index=lambda: state["idx"],
        total_steps=lambda: total,
        on_finished=on_finished,
    )
    player.set_capability("step_back", True)
    return player


def test_player_manual_stepping() -> None:
    state = {"idx": 0, "finished": 0}
    player = _build_player(state)
    player.step_forward()
    assert state["idx"] == 1
    player.step_back()
    assert state["idx"] == 0
    player.step_forward()
    player.step_forward()
    player.step_forward()
    assert state["idx"] == 3
    assert state["finished"] == 1


def test_player_elapsed_independent_of_fps(qtbot):  # noqa: F811
    state = {"idx": 0, "finished": 0}
    player = _build_player(state, total=100)

    player.set_visual_fps(60)
    player.play()
    qtbot.wait(100)
    player.pause()
    elapsed_fast = player.elapsed_seconds()
    steps_fast = state["idx"]

    state["idx"] = 0
    state["finished"] = 0
    player.reset()
    player.set_visual_fps(10)
    player.play()
    qtbot.wait(100)
    player.pause()
    elapsed_slow = player.elapsed_seconds()
    steps_slow = state["idx"]

    assert elapsed_fast > 0
    assert abs(elapsed_fast - elapsed_slow) < 0.1
    assert steps_fast > steps_slow  # fewer frames at low FPS but elapsed similar


def test_player_backpressure_emits_once(qtbot):  # noqa: F811
    state = {"idx": 0, "finished": 0}
    player = _build_player(state, total=500)
    player.set_step_caps(per_tick=2, per_second=5)
    spy = QSignalSpy(player.backpressure)
    player.play()
    qtbot.wait(500)
    player.pause()
    assert len(spy) <= 2  # enter + exit at most


def test_player_manual_step_updates_elapsed() -> None:
    state = {"idx": 0, "finished": 0}
    player = _build_player(state, total=5)
    baseline_wall = player.elapsed_seconds()
    baseline_logical = player.logical_seconds()
    player.step_forward()
    assert player.elapsed_seconds() == pytest.approx(baseline_wall)
    assert player.logical_seconds() > baseline_logical
    player.step_back()
    assert player.logical_seconds() == pytest.approx(0.0, abs=1e-6)


def _steps_between(player, clock, fired, seconds, interval):
    """Run the timer callback by hand on a clock we control and count the steps."""
    before = len(fired)
    for _ in range(int(seconds / interval)):
        clock[0] += interval
        player.findChild(QTimer).timeout.emit()
    return len(fired) - before


def _clocked_player(monkeypatch):
    clock, fired = [100.0], []
    monkeypatch.setattr("app.core.player.perf_counter", lambda: clock[0])
    player = Player(
        step_forward=lambda: fired.append(1) or True,
        step_index=lambda: len(fired),
        total_steps=lambda: 0,
        on_finished=lambda: None,
    )
    return player, clock, fired


def test_a_steady_speed_is_kept(qapp, monkeypatch):
    player, clock, fired = _clocked_player(monkeypatch)
    player.set_visual_fps(10)
    player.play()
    assert abs(_steps_between(player, clock, fired, 5.0, 0.1) - 50) <= 2


def test_raising_the_speed_does_not_cause_a_burst(qapp, monkeypatch):
    player, clock, fired = _clocked_player(monkeypatch)
    player.set_visual_fps(5)
    player.play()
    _steps_between(player, clock, fired, 10.0, 0.2)
    player.set_visual_fps(50)
    assert _steps_between(player, clock, fired, 1.0, 0.02) <= 52


def test_a_slow_machine_catches_up_after_a_pause_too(qapp, monkeypatch):
    player, clock, fired = _clocked_player(monkeypatch)
    player.set_visual_fps(20)
    player.play()
    assert _steps_between(player, clock, fired, 5.0, 0.1) >= 98
    player.pause()
    clock[0] += 30.0
    player.play()
    assert _steps_between(player, clock, fired, 5.0, 0.1) >= 98
