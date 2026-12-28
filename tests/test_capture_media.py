from math import isclose

from PyQt6.QtCore import QSettings

from app.algos.registry import load_all_algorithms
from app.ui_compare.window import CompareView
from app.ui_single.window import SuiteWindow
from scripts.dev import capture_media as capture


def test_recording_tracks_playback_through_last_frame(qapp, monkeypatch, tmp_path):
    settings = QSettings(str(tmp_path / "test.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr("app.core.base.QSettings", lambda: settings)
    monkeypatch.setattr("app.ui_single.window.QSettings", lambda *_: settings)
    load_all_algorithms()
    window = SuiteWindow()
    window.select_algorithm("Bubble Sort")
    viz = window.viz
    capture._prime(qapp, viz)
    total = viz.total_steps()
    assert total > 1
    assert viz.lbl_scrub.text() == f"Step: 0/{total}"
    for step in range(1, total + 1):
        capture._advance(viz)
        seconds = step / capture._VIDEO_FPS
        assert isclose(viz.pane.logical_seconds(), seconds)
        assert f"{step}/{total}" in viz.chip_steps.text()
        assert (viz.sld_scrub.value(), viz.sld_scrub.maximum()) == (step, total)
        assert viz.lbl_scrub.text() == f"Step: {step}/{total}"
    assert viz._array == sorted(capture._dataset())
    window.close()


def test_applied_dataset_cancels_pending_input_but_new_edits_still_schedule(qapp):
    load_all_algorithms()
    view = CompareView()
    view.array_edit.setText("4,3,2")
    assert view._input_debounce_timer.isActive()
    view.prepare_dataset([3, 1, 2])
    assert not view._input_debounce_timer.isActive()
    view.array_edit.setText("2,1")
    assert view._input_debounce_timer.isActive()
    view.close()
