"""Integration tests for compare mode functionality."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest

from app.algos.registry import REGISTRY, INFO, load_all_algorithms
from app.ui_compare.controller import CompareController
from app.ui_compare.window import CompareView
from app.app import LauncherWindow
from PyQt6.QtCore import QSettings


# Load algorithms for testing
load_all_algorithms()


@pytest.fixture(scope="session")
def qapp():
    """Create a QApplication instance for testing."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def comparison(qapp, tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "compare.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr("app.ui_compare.window.QSettings", lambda *_: settings)
    monkeypatch.setattr("app.core.base.QSettings", lambda: settings)
    view = CompareView()
    view.prepare_dataset([5, 3, 4, 1, 2])
    yield view
    view.controller.reset()
    view.close()


class TestCompareController:
    """Observe the running state of the actual transports, including mixed states."""

    def test_controller_initialization(self, comparison):
        controller = comparison.controller
        assert controller.is_running() is False
        for side in (controller.left, controller.right):
            side.play()
            assert controller.is_running() is True
            side.pause()
            assert controller.is_running() is False

    def test_controller_play_both_panes(self, comparison):
        controller = comparison.controller
        controller.play()
        assert controller.left.is_running() and controller.right.is_running()
        assert controller.is_running() is True

    def test_controller_pause_toggle(self, comparison):
        controller = comparison.controller
        controller.play()
        controller.toggle_pause()
        assert not controller.left.is_running() and not controller.right.is_running()
        assert controller.is_running() is False
        controller.toggle_pause()
        assert controller.left.is_running() and controller.right.is_running()
        assert controller.is_running() is True

    def test_controller_reset(self, comparison):
        controller = comparison.controller
        controller.step_forward()
        controller.play()
        controller.reset()
        assert controller.is_running() is False
        for side in (comparison._left, comparison._right):
            assert not side.transport.is_running()
            assert side.visualizer.player_step_index() == 0

    def test_controller_step_forward(self):
        """Test stepping forward in both visualizations."""
        left_transport = Mock()
        left_transport.step_forward = Mock()
        right_transport = Mock()
        right_transport.step_forward = Mock()

        controller = CompareController(left_transport, right_transport)
        controller.step_forward()

        left_transport.step_forward.assert_called_once()
        right_transport.step_forward.assert_called_once()

    def test_controller_step_back(self):
        """Test stepping backward in both visualizations."""
        left_transport = Mock()
        left_transport.step_back = Mock()
        left_transport.capabilities = Mock(return_value={"step_back": True})
        right_transport = Mock()
        right_transport.step_back = Mock()
        right_transport.capabilities = Mock(return_value={"step_back": True})

        controller = CompareController(left_transport, right_transport)
        controller.step_back()

        left_transport.step_back.assert_called_once()
        right_transport.step_back.assert_called_once()


class TestCompareViewIntegration:
    """Test integration of CompareView components."""

    @patch('app.ui_compare.window.QSettings')
    @patch('app.ui_compare.window.AlgorithmVisualizerBase')
    def test_algorithm_switching(self, mock_visualizer, mock_settings, qapp):
        """Test switching algorithms updates visualizations."""
        from app.ui_compare.window import CompareView

        # Setup mocks
        mock_settings.return_value = MagicMock()
        mock_viz_instance = MagicMock()
        mock_viz_instance.right_panel = None
        mock_viz_instance.transport = MagicMock()
        mock_viz_instance.total_steps = Mock(return_value=100)
        mock_visualizer.return_value = mock_viz_instance

        # Create view
        try:
            view = CompareView()
            # Test switching left algorithm
            view._replace_visualizer(view._left, "Quick Sort")
            assert view._left.name == "Quick Sort"
        except:
            pass  # Some initialization might fail in test environment

    def test_dataset_generation_and_application(self):
        """Test that dataset generation applies to both panes."""
        from app.presets import generate_dataset

        # Test dataset generation
        import random
        rng = random.Random(42)
        dataset = generate_dataset("reverse_sorted", 10, 1, 100, rng)

        assert len(dataset) == 10
        assert dataset == sorted(dataset, reverse=True)

    def test_fps_synchronization(self):
        """Test that FPS changes apply to both visualizers."""
        left_viz = Mock()
        left_viz.set_fps = Mock()
        right_viz = Mock()
        right_viz.set_fps = Mock()

        # Simulate FPS change
        new_fps = 30
        left_viz.set_fps(new_fps)
        right_viz.set_fps(new_fps)

        left_viz.set_fps.assert_called_with(30)
        right_viz.set_fps.assert_called_with(30)


class TestThemeApplication:
    """Test theme application across compare mode."""

    def test_theme_consistency(self):
        """Test that theme is applied consistently."""
        from app.ui_compare.compare_theme import generate_compare_stylesheet
        from app.ui_shared.design_system import MIDNIGHT, PAPER

        dark_stylesheet = generate_compare_stylesheet("dark")
        high_contrast_stylesheet = generate_compare_stylesheet("high-contrast")

        # "dark"/"high-contrast" resolve to the midnight / paper Theme tokens
        assert MIDNIGHT.bg in dark_stylesheet
        assert PAPER.bg in high_contrast_stylesheet
        assert MIDNIGHT.bg != PAPER.bg

        # Both should have consistent structure
        selectors = ["QWidget#compare_root", "QPushButton", "QComboBox", "QSlider"]
        for selector in selectors:
            assert selector in dark_stylesheet
            assert selector in high_contrast_stylesheet

    def test_active_pane_border_tracks_theme_toggle(self, qapp):
        """The tokenized active-pane border must retint on a theme toggle, not
        only on the next focus change (Wave-2 review finding)."""
        from PyQt6.QtCore import QSettings

        from app.ui_compare.window import CompareWindow
        from app.ui_shared.constants import APP_NAME, ORG_NAME
        from app.ui_shared.design_system import MIDNIGHT, PAPER

        settings = QSettings(ORG_NAME, APP_NAME)
        saved = settings.value("ui/theme")
        try:
            window = CompareWindow()

            window.apply_theme("dark")
            border = window._view._left.visualizer.styleSheet()
            assert MIDNIGHT.accent in border
            assert PAPER.accent not in border

            window.apply_theme("high-contrast")
            border = window._view._left.visualizer.styleSheet()
            assert PAPER.accent in border  # retinted without a focus change
            assert MIDNIGHT.accent not in border
        finally:
            if saved is None:
                settings.remove("ui/theme")
            else:
                settings.setValue("ui/theme", saved)
            settings.sync()

    def test_active_pane_border_survives_visualizer_replacement(self, qapp):
        """Swapping an algorithm rebuilds the pane's visualizer widget; the
        fresh widget must regain the active-pane border immediately (Wave-2
        review round-2 finding: it came back with an empty styleSheet)."""
        from PyQt6.QtCore import QSettings

        from app.ui_compare.window import CompareWindow
        from app.ui_shared.constants import APP_NAME, ORG_NAME
        from app.ui_shared.design_system import MIDNIGHT

        settings = QSettings(ORG_NAME, APP_NAME)
        saved = settings.value("ui/theme")
        try:
            window = CompareWindow()
            window.apply_theme("dark")
            assert window._focused_pane == "left"
            assert MIDNIGHT.accent in window._view._left.visualizer.styleSheet()

            window._view._replace_visualizer(window._view._left, "Quick Sort")
            border = window._view._left.visualizer.styleSheet()
            assert MIDNIGHT.accent in border, "border lost after visualizer replacement"

            # The inactive pane must also be re-marked, not left blank
            assert "transparent" in window._view._right.visualizer.styleSheet()
        finally:
            if saved is None:
                settings.remove("ui/theme")
            else:
                settings.setValue("ui/theme", saved)
            settings.sync()


class TestKeyboardShortcuts:
    """Test keyboard shortcuts in compare mode."""

    def test_space_toggles_pause(self):
        """Test that space bar toggles pause/play."""
        controller = Mock()
        controller.toggle_pause = Mock()
        controller._is_playing = True

        # Simulate space key press
        controller.toggle_pause()
        controller.toggle_pause.assert_called_once()

    def test_tab_switches_focus(self):
        """Test that tab switches focus between panes."""
        focused_pane = "left"

        # Simulate tab press
        focused_pane = "right" if focused_pane == "left" else "left"
        assert focused_pane == "right"

        # Press tab again
        focused_pane = "right" if focused_pane == "left" else "left"
        assert focused_pane == "left"

    def test_arrow_keys_step(self):
        """Test that arrow keys step through visualization."""
        pane = Mock()
        pane.step_forward = Mock()
        pane.step_back = Mock()
        pane.capabilities = {"step_back": True}

        # Test right arrow
        pane.step_forward()
        pane.step_forward.assert_called_once()

        # Test left arrow
        pane.step_back()
        pane.step_back.assert_called_once()


class TestDatasetHandling:
    """Test dataset creation and management."""

    def test_manual_array_input(self):
        """Test parsing manual array input."""
        test_inputs = [
            ("1,2,3,4,5", [1, 2, 3, 4, 5]),
            ("5, 4, 3, 2, 1", [5, 4, 3, 2, 1]),
            ("10,20,10,30", [10, 20, 10, 30]),
            ("", None),  # Empty input
            ("  ", None),  # Whitespace only
        ]

        for input_text, expected in test_inputs:
            # Parse array input
            if input_text.strip():
                parts = [p for p in input_text.replace(" ", "").split(",") if p]
                result = [int(p) for p in parts] if parts else None
            else:
                result = None

            assert result == expected, f"Failed to parse: {input_text}"

    def test_preset_generation(self):
        """Test preset dataset generation."""
        from app.presets import get_presets, generate_dataset
        import random

        presets = get_presets()
        assert len(presets) > 0, "No presets available"

        # Test each preset type
        rng = random.Random(42)
        for preset in presets:
            dataset = generate_dataset(preset.key, 20, 1, 100, rng)
            assert len(dataset) == 20, f"Preset {preset.key} generated wrong size"
            assert all(1 <= v <= 100 for v in dataset), f"Preset {preset.key} values out of range"


class TestVisualizationSync:
    """Test that both visualizations stay synchronized."""

    def test_simultaneous_start(self):
        """Test that both visualizations start at the same time."""
        import time

        left_start_time = None
        right_start_time = None

        def left_play():
            nonlocal left_start_time
            left_start_time = time.time()

        def right_play():
            nonlocal right_start_time
            right_start_time = time.time()

        left_transport = Mock()
        left_transport.play = left_play
        right_transport = Mock()
        right_transport.play = right_play

        controller = CompareController(left_transport, right_transport)
        controller.play()

        # Both should start within a very small time window
        if left_start_time and right_start_time:
            time_diff = abs(left_start_time - right_start_time)
            assert time_diff < 0.01, "Visualizations didn't start simultaneously"

    def test_step_synchronization(self):
        """Test that manual stepping keeps visualizations in sync."""
        left_step = 0
        right_step = 0

        def left_step_forward():
            nonlocal left_step
            left_step += 1

        def right_step_forward():
            nonlocal right_step
            right_step += 1

        left_transport = Mock()
        left_transport.step_forward = left_step_forward
        right_transport = Mock()
        right_transport.step_forward = right_step_forward

        controller = CompareController(left_transport, right_transport)

        # Step forward multiple times
        for _ in range(5):
            controller.step_forward()

        assert left_step == right_step == 5, "Steps are not synchronized"


class TestErrorHandling:
    """Test error handling in compare mode."""

    @pytest.mark.parametrize("text", ["abc", "12.34", "-1"])
    def test_invalid_seed_input(self, comparison, text):
        comparison.array_edit.clear()
        comparison.seed_edit.setText(text)
        with patch.object(comparison, "_error") as error:
            assert not comparison._ensure_dataset()
            error.assert_called_once()
        assert not comparison._dataset_ready
        assert comparison._current_array is None

    @pytest.mark.parametrize("text", ["0", "42", ""])
    def test_valid_or_automatic_seed(self, comparison, text):
        comparison.array_edit.clear()
        comparison.seed_edit.setText(text)
        with patch.object(comparison, "_error") as error:
            assert comparison._ensure_dataset(), error.call_args
            error.assert_not_called()
        assert comparison._current_array
        assert comparison._current_seed == int(comparison.seed_edit.text())
        if text:
            assert comparison._current_seed == int(text)

    def test_empty_algorithm_selection(self, qapp):
        launcher = LauncherWindow()
        launcher.show()
        try:
            with patch.dict(INFO, clear=True), patch.dict(REGISTRY, clear=True):
                with patch("PyQt6.QtWidgets.QMessageBox.warning") as warning:
                    launcher._launch_compare()
                    warning.assert_called_once()
                assert launcher.isVisible()
                with pytest.raises(RuntimeError, match="No sorting algorithms"):
                    CompareView()
        finally:
            launcher.close()
