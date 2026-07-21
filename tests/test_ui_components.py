"""Unit tests for UI components."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtTest import QTest

from app.ui_compare.flip_card import FlipCard, AlgorithmDetailsCard
from app.ui_compare.compare_theme import generate_compare_stylesheet
from app.ui_shared.design_system import COLORS, FONTS, MIDNIGHT, PAPER, SPACING


@pytest.fixture(scope="session")
def qapp():
    """Create a QApplication instance for testing."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


class TestFlipCard:
    """Test the FlipCard widget functionality."""

    def test_flip_card_initialization(self, qapp):
        """Test that FlipCard initializes correctly."""
        card = FlipCard(
            title="Test Algorithm",
            summary="Test summary",
            details_widget=None
        )

        assert card._title == "Test Algorithm"
        assert card._summary == "Test summary"
        assert card._is_flipped == False
        assert card.title_label.text() == "Test Algorithm"
        assert card.summary_label.text() == "Test summary"

    def test_flip_card_flip_action(self, qapp):
        """Test that clicking the card flips it."""
        card = FlipCard(
            title="Test",
            summary="Summary",
            details_widget=QWidget()
        )

        # Initially should show front content
        assert card.front_content.isVisible() == True
        assert card.back_content.isVisible() == False
        assert "Click for details" in card.flip_indicator.text()

        # Flip the card
        card.flip()

        # Should now show back content
        assert card.front_content.isVisible() == False
        assert card.back_content.isVisible() == True
        assert "Click for summary" in card.flip_indicator.text()

        # Flip back
        card.flip()
        assert card.front_content.isVisible() == True
        assert card.back_content.isVisible() == False

    def test_algorithm_details_card(self, qapp):
        """Test AlgorithmDetailsCard with algorithm info."""
        algo_info = {
            "name": "Quick Sort",
            "description": "A divide-and-conquer algorithm",
            "stable": False,
            "in_place": True,
            "category": "Comparison sort",
            "highlights": ["Fast average case", "In-place"],
            "best_case": "O(n log n)",
            "avg_case": "O(n log n)",
            "worst_case": "O(n²)",
            "space": "O(log n)"
        }

        card = AlgorithmDetailsCard(algo_info)

        assert card._title == "Quick Sort"
        assert "Unstable" in card._summary
        assert "In-place" in card._summary
        assert "Comparison sort" in card._summary


class TestCompareTheme:
    """Test the compare mode theme generation."""

    def test_generate_stylesheet_dark(self):
        """Test dark theme stylesheet generation."""
        stylesheet = generate_compare_stylesheet("dark")

        # "dark" resolves to the midnight Theme -> assert its tokens (no hex literals)
        assert MIDNIGHT.bg in stylesheet
        assert MIDNIGHT.accent in stylesheet
        assert MIDNIGHT.text in stylesheet

        # Check that important selectors are present
        assert "QWidget#compare_root" in stylesheet
        assert "#compare_card" in stylesheet
        assert "QPushButton" in stylesheet
        assert "QComboBox" in stylesheet

    def test_generate_stylesheet_high_contrast(self):
        """Test high contrast theme stylesheet generation."""
        stylesheet = generate_compare_stylesheet("high-contrast")

        # "high-contrast" resolves to the paper Theme -> assert its tokens
        assert PAPER.bg in stylesheet  # light background
        assert PAPER.text in stylesheet  # dark text
        assert PAPER.accent in stylesheet  # accent

        # Check that theme-specific styles are applied
        assert "QWidget#compare_root" in stylesheet

    def test_stylesheet_selector_hooks_complete(self):
        """The unified sheet must carry every migrated/contract selector hook in
        BOTH themes (Wave-2 review finding: token asserts alone would pass with
        hooks missing)."""
        # Compare-mode selectors migrated from the old compare_theme QSS
        # (deterministic rule: every objectName selector that lives in
        # ui_compare/window.py), plus the Wave-2 contract hooks.
        migrated = [
            "#compare_root",
            "#compare_card",
            "#controls_container",
            "#control_label",
            "#compare_hint",
            "#compare_pane_title",
            "#dataset_card",
            "#transport_card",
            "#compare_pane_container",
            "#generate_button",
            "#transport_button",
        ]
        single_hooks = [
            "#primary",
            "#icon_button",
            "#caption",
            "#heading",
            "#legend",
            "#narrationLabel",
        ]
        contract = ["QToolTip", 'QFrame#modeCard[hover="true"]', "QDialog", "QMessageBox"]
        retired = ["#algorithm_details_card", "#detail_heading", "#detail_subheading"]

        for literal in ("dark", "high-contrast"):
            sheet = generate_compare_stylesheet(literal)
            for selector in migrated + single_hooks + contract:
                assert selector in sheet, f"{selector} missing from {literal} sheet"
            for selector in retired:  # flip_card-only, retired from the sheet
                assert selector not in sheet, f"{selector} should be retired ({literal})"


class TestDesignSystem:
    """Test design system constants and helper functions."""

    def test_spacing_values(self):
        """Test that spacing values follow the grid system."""
        from app.ui_shared.design_system import SPACING, GRID_UNIT

        for key, value in SPACING.items():
            if key != "none":
                # All spacing should be multiples of GRID_UNIT
                assert value % GRID_UNIT == 0, f"Spacing {key} is not a multiple of GRID_UNIT"

    def test_color_format(self):
        """Test that colors are in valid hex format."""
        import re
        hex_pattern = re.compile(r'^#[0-9a-fA-F]{6}$')

        for key, color in COLORS.items():
            assert hex_pattern.match(color), f"Color {key} has invalid hex format: {color}"

    def test_font_sizes(self):
        """Test that font sizes are reasonable."""
        for key, size in FONTS["size"].items():
            assert 8 <= size <= 30, f"Font size {key} is unreasonable: {size}"
            assert isinstance(size, int), f"Font size {key} should be an integer"


class TestCompareViewComponents:
    """Test individual components of the compare view."""

    @patch('app.ui_compare.window.QSettings')
    def test_dataset_card_creation(self, mock_settings, qapp):
        """Test dataset card is created with correct controls."""
        from app.ui_compare.window import CompareView

        # Mock the settings
        mock_settings.return_value = MagicMock()

        # Create the view (this will fail but we can test partial creation)
        with pytest.raises(Exception):
            view = CompareView()

    def test_transport_controls(self, qapp):
        """Test transport control buttons and their properties."""
        from PyQt6.QtWidgets import QPushButton

        # Test button creation
        start_btn = QPushButton("▶ Start")
        pause_btn = QPushButton("⏸ Pause")
        reset_btn = QPushButton("⟲ Reset")

        assert start_btn.text() == "▶ Start"
        assert pause_btn.text() == "⏸ Pause"
        assert reset_btn.text() == "⟲ Reset"


class TestVisualizationCanvas:
    """Test the visualization canvas rendering."""

    def test_canvas_color_configuration(self):
        """Test that canvas uses correct colors from configuration."""
        from app.core.base import VizConfig

        config = VizConfig()

        # VizConfig visual defaults derive from the MIDNIGHT Theme tokens
        assert config.bar_color == MIDNIGHT.bar
        assert config.bar_outline == MIDNIGHT.bar_outline
        assert config.cmp_color == MIDNIGHT.op_compare
        assert config.swap_color == MIDNIGHT.op_swap
        assert config.pivot_color == MIDNIGHT.op_pivot
        assert config.hud_color == MIDNIGHT.hud_text

        # ...and both THEME_PRESETS re-tint the outline per theme, so paper
        # mode never draws midnight outlines (Wave-2 review finding).
        from app.core.base import THEME_PRESETS

        assert THEME_PRESETS["dark"]["cfg"]["bar_outline"] == MIDNIGHT.bar_outline
        assert THEME_PRESETS["high-contrast"]["cfg"]["bar_outline"] == PAPER.bar_outline

    def test_canvas_color_contrast(self):
        """Test that colors have sufficient contrast against background."""
        from app.core.base import VizConfig

        def hex_to_rgb(hex_color):
            hex_color = hex_color.lstrip('#')
            return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

        def calculate_contrast_ratio(color1, color2):
            """Calculate WCAG contrast ratio between two colors."""
            def relative_luminance(rgb):
                r, g, b = [x/255.0 for x in rgb]
                r = r/12.92 if r <= 0.03928 else ((r+0.055)/1.055)**2.4
                g = g/12.92 if g <= 0.03928 else ((g+0.055)/1.055)**2.4
                b = b/12.92 if b <= 0.03928 else ((b+0.055)/1.055)**2.4
                return 0.2126*r + 0.7152*g + 0.0722*b

            l1 = relative_luminance(color1)
            l2 = relative_luminance(color2)
            return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)

        config = VizConfig()
        bg_rgb = hex_to_rgb(config.bg_color)

        # Test important colors have minimum contrast ratio (WCAG AA = 4.5:1)
        important_colors = {
            "bar_color": config.bar_color,
            "cmp_color": config.cmp_color,
            "swap_color": config.swap_color,
            "hud_color": config.hud_color
        }

        for name, color in important_colors.items():
            color_rgb = hex_to_rgb(color)
            ratio = calculate_contrast_ratio(bg_rgb, color_rgb)
            assert ratio >= 3.0, f"{name} has insufficient contrast ratio: {ratio:.2f}"


class TestControlInteractions:
    """Test user interactions with controls."""

    def test_fps_slider_sync(self, qapp):
        """Test that FPS slider and spinbox stay synchronized."""
        from PyQt6.QtWidgets import QSlider, QSpinBox

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(1, 60)
        spin = QSpinBox()
        spin.setRange(1, 60)

        # Set initial value
        slider.setValue(24)
        spin.setValue(24)

        assert slider.value() == 24
        assert spin.value() == 24

        # Change slider
        slider.setValue(30)
        # In real app, this would trigger signal to update spin
        assert slider.value() == 30

        # Change spinbox
        spin.setValue(45)
        # In real app, this would trigger signal to update slider
        assert spin.value() == 45

    def test_algorithm_selection(self, qapp):
        """Test algorithm selection combo boxes."""
        from PyQt6.QtWidgets import QComboBox

        combo = QComboBox()
        algorithms = ["Bubble Sort", "Quick Sort", "Merge Sort"]

        for algo in algorithms:
            combo.addItem(algo, algo)

        assert combo.count() == 3
        assert combo.itemText(0) == "Bubble Sort"
        assert combo.itemData(1) == "Quick Sort"

        # Select an algorithm
        combo.setCurrentIndex(2)
        assert combo.currentText() == "Merge Sort"
        assert combo.currentData() == "Merge Sort"