"""Wave 4 §S1.7 executable invariants — the pinned spec the builder delivers.

Five invariants transcribed from docs/redesign/DESIGN-wave4.md §S1.7, each run
in BOTH themes; a failure names the violated spec line. The sidebar delegate is
now the Primer-style ActionList (:class:`SidebarDelegate`) that replaced the
success/error complexity pills.

Snapshots and restores every QSettings key these windows touch so the
developer's stored prefs are never clobbered.
"""

from __future__ import annotations

from collections.abc import Generator

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import QApplication, QPushButton

from app.algos.registry import INFO, load_all_algorithms
from app.ui_shared.constants import APP_NAME, ORG_NAME
from app.ui_shared.design_system import theme_for_settings
from app.ui_shared.professional_theme import generate_stylesheet
from app.ui_single.window import SidebarDelegate, SuiteWindow

load_all_algorithms()

THEMES = ("dark", "high-contrast")
PRIMARY_NAMES = {"primary", "generate_button"}

# The exact display transform §S1.7a pins: strip the O(...) wrapper, map the
# ASCII "n^2" to the unicode superscript for DISPLAY only. Covers every live
# AlgoInfo.complexity["avg"] value.
EXPECTED_DISPLAY = {
    "O(n^2)": "n²",
    "O(n log n)": "n log n",
    "O(n + k)": "n + k",
    "O(d(n + k))": "d(n + k)",
}


@pytest.fixture()
def clean_settings() -> Generator[QSettings, None, None]:
    settings = QSettings(ORG_NAME, APP_NAME)
    keys = (
        "ui/theme",
        "single/selected_algo",
        "single/hud_visible",
        "main/geometry",
        "viz/last_input",
        "viz/preset",
        "viz/seed",
        "viz/fps",
        "viz/show_values",
        "compare/left",
        "compare/right",
        "compare/preset",
        "compare/seed",
        "compare/fps",
        "compare/show_values",
        "compare/left/hud_visible",
        "compare/right/hud_visible",
    )
    saved = {key: settings.value(key) for key in keys}
    yield settings
    for key, value in saved.items():
        if value is None:
            settings.remove(key)
        else:
            settings.setValue(key, value)
    settings.sync()


def _visible_primaries(window) -> list[str]:
    return [
        b.text()
        for b in window.findChildren(QPushButton)
        if b.objectName() in PRIMARY_NAMES and b.isVisibleTo(window)
    ]


# --------------------------------------------------------------- invariant 1 --


def test_inv1_delegate_spec_constants() -> None:
    """Delegate spec-constant pins (§S1.7a bullet 7)."""
    assert SidebarDelegate.ROW_HEIGHT == 40, "ROW_HEIGHT must be 40 (spec 38-42)"
    assert SidebarDelegate.INDICATOR_PX == 3, "left indicator bar must be 3px"
    assert SidebarDelegate.MAX_RADIUS <= 6, "corner radius must be <= 6"
    assert SidebarDelegate.COMPLEXITY_TOKEN == "text_secondary", (
        "complexity is ONE color: text_secondary"
    )


# --------------------------------------------------------------- invariant 3 --


@pytest.mark.parametrize("literal", THEMES)
def test_inv3_complexity_text_stripped_mono_one_color(
    qapp: QApplication, clean_settings: QSettings, literal: str
) -> None:
    """Complexity column: display stripped of O(), monospace family, ONE color =
    text_secondary (§S1.7a; spec invariant 3)."""
    window = SuiteWindow()
    window.apply_theme(literal)
    try:
        delegate = window._sidebar_delegate
        theme = theme_for_settings(literal)

        # ONE color for every value.
        assert delegate.complexity_color() == QColor(theme.text_secondary)

        # Monospace family (resolved font helper).
        assert delegate.complexity_font(QFont()).styleHint() == QFont.StyleHint.Monospace

        # Every child row derives its DISPLAY from AlgoInfo.complexity["avg"],
        # stripped of the O(...) wrapper, ASCII "n^2" mapped to "n²".
        for key in INFO:
            avg = INFO[key].complexity.get("avg", "")
            disp = delegate.format_complexity(avg)
            assert avg in EXPECTED_DISPLAY, f"unexpected avg literal {avg!r} for {key}"
            assert disp == EXPECTED_DISPLAY[avg], (key, avg, disp)
            assert not disp.startswith("O("), f"O() wrapper not stripped for {key}"
            assert "n^2" not in disp, f"ASCII caret survived display for {key}"

        # The underlying data stays ASCII (display-only transform).
        assert INFO["Bubble Sort"].complexity["avg"] == "O(n^2)"
    finally:
        window.close()


# --------------------------------------------------------------- invariant 2 --


@pytest.mark.parametrize("literal", THEMES)
def test_inv2_pixels_pills_extinct_and_accent_indicator(
    qapp: QApplication, clean_settings: QSettings, literal: str
) -> None:
    """Offscreen render of the sidebar viewport (§S1.7a; spec invariant 2):
    NO pixel equals danger/success/op_key (pills extinct); the selected row's
    band carries theme.accent pixels (the 3px left indicator)."""
    window = SuiteWindow()
    window.apply_theme(literal)
    try:
        window.resize(1000, 800)
        window.show()
        qapp.processEvents()
        window.select_algorithm("Quick Sort")
        qapp.processEvents()

        theme = theme_for_settings(literal)
        sidebar = window._sidebar
        image = sidebar.viewport().grab().toImage()
        width, height = image.width(), image.height()

        banned = {theme.danger.lower(), theme.success.lower(), theme.op_key.lower()}
        accent = QColor(theme.accent).name().lower()

        selected_index = sidebar.indexFromItem(window._item_by_key["Quick Sort"])
        band = sidebar.visualRect(selected_index)

        banned_hits = 0
        accent_in_band = 0
        for y in range(0, height, 2):
            in_band = band.top() <= y <= band.bottom()
            for x in range(width):
                hex_name = QColor(image.pixel(x, y)).name().lower()
                if hex_name in banned:
                    banned_hits += 1
                if in_band and hex_name == accent:
                    accent_in_band += 1

        assert banned_hits == 0, (
            f"{literal}: pill colors (danger/success/op_key) still painted in the sidebar"
        )
        assert accent_in_band > 0, (
            f"{literal}: selected row is missing the 3px accent left indicator"
        )
    finally:
        window.close()


# --------------------------------------------------------------- invariant 4 --


@pytest.mark.parametrize("literal", THEMES)
def test_inv4_one_visible_primary_single(
    qapp: QApplication, clean_settings: QSettings, literal: str
) -> None:
    """Exactly ONE visible accent-filled primary button in the single window
    (§S1.7b; spec invariant 4)."""
    window = SuiteWindow()
    window.apply_theme(literal)
    try:
        primaries = _visible_primaries(window)
        assert len(primaries) == 1, primaries
    finally:
        window.close()


@pytest.mark.parametrize("literal", THEMES)
def test_inv4_one_visible_primary_compare(
    qapp: QApplication, clean_settings: QSettings, literal: str
) -> None:
    """Exactly ONE visible accent-filled primary button in the compare window
    (§S1.7b; spec invariant 4)."""
    from app.ui_compare.window import CompareWindow

    window = CompareWindow()
    window.apply_theme(literal)
    try:
        primaries = _visible_primaries(window)
        assert len(primaries) == 1, primaries
    finally:
        window.close()


# --------------------------------------------------------------- invariant 5 --


@pytest.mark.parametrize("literal", THEMES)
def test_inv5_fps_holder_and_extension_styled(
    qapp: QApplication, clean_settings: QSettings, literal: str
) -> None:
    """FPS holder is named + transparent via the GLOBAL sheet (not per-widget),
    and the overflow extension is styled (§S1.7c; spec invariant 5).

    NOTE: the transparent-bg effect is a real-display artifact that offscreen
    does NOT reproduce — the objectName + global-sheet rule are asserted here;
    the live paint is flagged for the conductor's live-check.
    """
    window = SuiteWindow()
    window.apply_theme(literal)
    try:
        holder = window.viz.fps_holder
        assert holder.objectName() == "fpsHolder"
        # The transparent bg comes from the app sheet, so no per-widget sheet.
        assert holder.styleSheet() == ""

        sheet = generate_stylesheet(theme_for_settings(literal))
        assert "#fpsHolder" in sheet, "fps holder rule absent from the global sheet"
        assert "QToolBar::extension" in sheet, "overflow extension not styled in the global sheet"
    finally:
        window.close()
