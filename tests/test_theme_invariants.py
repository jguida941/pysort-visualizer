"""Design-contract invariant bank (lightweight semantic-TDD adaptation).

Sweeping executable invariants derived from docs/redesign/DESIGN-wave2.md,
authored so adversarial review rounds CLASSIFY instead of DISCOVER: every
Wave-2 codex finding about theming was an instance of one enumerable
contract — "after apply_theme(X), no surface carries residue of the other
theme" — plus gate-honesty and single-owner rules. This bank makes those
contracts executable and extensible per wave.

Discipline (from the review-convergence protocol in BUILD-STATE.md):
- Known bugs are tracked as strict xfails ("executable debt"): they MUST
  fail while the bug exists; when the owning wave fixes them, pytest errors
  on XPASS and the marker is consciously removed. Never prose-only debt.
- New waves EXTEND this bank before building (contracts -> invariants),
  and codex review is requested only after the bank + gate are green.
"""

from __future__ import annotations

import re
from collections.abc import Generator
from pathlib import Path

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QLabel, QTextEdit, QWidget

from app.algos.registry import load_all_algorithms
from app.ui_shared.constants import APP_NAME, ORG_NAME
from app.ui_shared.design_system import (
    MIDNIGHT,
    PAPER,
    Theme,
    theme_for_settings,
)
from app.ui_shared.professional_theme import generate_stylesheet

load_all_algorithms()

SRC_ROOT = Path(__file__).resolve().parent.parent / "src"


@pytest.fixture(scope="session")
def qapp() -> Generator[QApplication, None, None]:
    instance = QApplication.instance()
    app = instance if isinstance(instance, QApplication) else QApplication([])
    yield app


@pytest.fixture()
def clean_settings() -> Generator[QSettings, None, None]:
    """Snapshot and restore the QSettings keys these invariants touch."""
    settings = QSettings(ORG_NAME, APP_NAME)
    keys = (
        "ui/theme",
        "viz/last_input",
        "viz/preset",
        "single/selected_algo",
        "single/hud_visible",
    )
    saved = {key: settings.value(key) for key in keys}
    yield settings
    for key, value in saved.items():
        if value is None:
            settings.remove(key)
        else:
            settings.setValue(key, value)
    settings.sync()


# ---------------------------------------------------------------- helpers --


def _theme_values(theme: Theme) -> set[str]:
    return {
        value.lower()
        for value in vars(theme).values()
        if isinstance(value, str) and value.startswith("#")
    }


def stale_hexes_for(target: Theme) -> set[str]:
    """Hex values that belong EXCLUSIVELY to the other theme."""
    other = PAPER if target is MIDNIGHT else MIDNIGHT
    return _theme_values(other) - _theme_values(target)


def sweep_stylesheets(root: QWidget, stale: set[str]) -> list[str]:
    """Every widget styleSheet must be free of the other theme's hexes."""
    offenders: list[str] = []
    for widget in [root, *root.findChildren(QWidget)]:
        sheet = widget.styleSheet()
        if not sheet:
            continue
        lower = sheet.lower()
        for hex_value in stale:
            if hex_value in lower:
                offenders.append(
                    f"{type(widget).__name__}(objectName={widget.objectName()!r}) "
                    f"styleSheet contains stale {hex_value}"
                )
    return offenders


def sweep_rich_text(root: QWidget, stale: set[str]) -> list[str]:
    """Rich-text surfaces (labels/browsers) must not embed stale theme hexes."""
    offenders: list[str] = []
    for widget in [root, *root.findChildren(QWidget)]:
        text = ""
        if isinstance(widget, QLabel):
            text = widget.text()
        elif isinstance(widget, QTextEdit):  # QTextBrowser subclasses QTextEdit
            text = widget.toHtml()
        if not text:
            continue
        lower = text.lower()
        for hex_value in stale:
            if hex_value in lower:
                offenders.append(
                    f"{type(widget).__name__}(objectName={widget.objectName()!r}) "
                    f"rich text contains stale {hex_value}"
                )
    return offenders


def _toggle(window: QWidget, literal: str) -> Theme:
    window.apply_theme(literal)  # type: ignore[attr-defined]
    return theme_for_settings(literal)


# ------------------------------------------------- token-table conformance --

# Transcribed verbatim from DESIGN-wave2.md §S1.1 (design is FINAL; drift in
# either direction must be a conscious design amendment, never an accident).
DESIGN_MIDNIGHT = {
    "bg": "#0d1117", "surface": "#161b22", "surface_raised": "#1c2330",
    "border": "#2d3648", "border_subtle": "#232b3a", "border_strong": "#3d4a63",
    "text": "#e6edf3", "text_secondary": "#9aa7b8", "text_muted": "#6b7689",
    "text_inverse": "#0d1117", "accent": "#4a9eff", "accent_hover": "#6bb1ff",
    "accent_active": "#2d7dd8", "success": "#3fb950", "warning": "#d29922",
    "danger": "#f85149", "viz_bg": "#0d1117", "bar": "#4a9eff",
    "bar_outline": "#0d0f14", "op_compare": "#fbbf24", "op_swap": "#f87171",
    "op_pivot": "#4ade80", "op_merge": "#a78bfa", "op_key": "#06b6d4",
    "op_shift": "#fb923c", "op_confirm": "#34d399", "hud_text": "#e6edf3",
    "list_hover": "#182230", "list_selected": "#1c2939",
}
DESIGN_PAPER = {
    "bg": "#f6f8fa", "surface": "#ffffff", "surface_raised": "#eef1f5",
    "border": "#d0d7de", "border_subtle": "#e3e8ee", "border_strong": "#afb8c1",
    "text": "#1f2328", "text_secondary": "#57606a", "text_muted": "#8b949e",
    "text_inverse": "#ffffff", "accent": "#0969da", "accent_hover": "#218bff",
    "accent_active": "#0550ae", "success": "#1a7f37", "warning": "#9a6700",
    "danger": "#cf222e", "viz_bg": "#ffffff", "bar": "#0969da",
    "bar_outline": "#d0d7de", "op_compare": "#bf8700", "op_swap": "#cf222e",
    "op_pivot": "#1a7f37", "op_merge": "#8250df", "op_key": "#0598bc",
    "op_shift": "#bc4c00", "op_confirm": "#1a7f37", "hud_text": "#1f2328",
    "list_hover": "#eef1f5", "list_selected": "#ddeafb",
}


class TestTokenTables:
    def test_midnight_matches_design_table(self) -> None:
        for field, expected in DESIGN_MIDNIGHT.items():
            assert getattr(MIDNIGHT, field) == expected, field
        assert MIDNIGHT.radius_control == 6 and MIDNIGHT.radius_card == 10
        assert MIDNIGHT.is_dark is True

    def test_paper_matches_design_table(self) -> None:
        for field, expected in DESIGN_PAPER.items():
            assert getattr(PAPER, field) == expected, field
        assert PAPER.radius_control == 6 and PAPER.radius_card == 10
        assert PAPER.is_dark is False

    def test_theme_for_settings_is_total(self) -> None:
        assert theme_for_settings("dark") is MIDNIGHT
        assert theme_for_settings("high-contrast") is PAPER  # hyphen literal!
        for junk in ("", "midnight", "paper", "DARK", "high contrast", "hc"):
            assert theme_for_settings(junk) is MIDNIGHT


# ------------------------------------------------- single stylesheet owner --


class TestSingleStylesheetOwner:
    def test_app_sheet_is_exactly_the_generator_output(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        for literal in ("dark", "high-contrast", "dark"):
            theme = _toggle(window, literal)
            assert qapp.styleSheet() == generate_stylesheet(theme), (
                f"app sheet is not the canonical generator output after {literal!r}"
            )

    def test_settings_writes_stay_in_legacy_literal_set(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        for requested in ("dark", "high-contrast", "bogus-theme"):
            window.apply_theme(requested)
            stored = clean_settings.value("ui/theme")
            assert stored in {"dark", "high-contrast"}, stored


# ------------------------------------------------ no-stale-theme residue ----


class TestNoStaleThemeResidue:
    """After apply_theme(X), NO surface may carry the other theme's colors.

    This is the single contract behind three separate Wave-2 codex findings
    (border-on-toggle, border-on-replacement, legend). Sweep, don't point-fix.
    """

    def test_launcher_stylesheets(self, qapp: QApplication, clean_settings: QSettings) -> None:
        from app.app import LauncherWindow

        clean_settings.setValue("ui/theme", "dark")
        clean_settings.sync()
        launcher = LauncherWindow()
        launcher._toggle_theme()  # -> high-contrast
        offenders = sweep_stylesheets(launcher, stale_hexes_for(PAPER))
        offenders += sweep_rich_text(launcher, stale_hexes_for(PAPER))
        launcher._toggle_theme()  # -> dark
        offenders += sweep_stylesheets(launcher, stale_hexes_for(MIDNIGHT))
        offenders += sweep_rich_text(launcher, stale_hexes_for(MIDNIGHT))
        assert not offenders, offenders

    def test_suite_stylesheets(self, qapp: QApplication, clean_settings: QSettings) -> None:
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        offenders: list[str] = []
        for literal in ("high-contrast", "dark"):
            theme = _toggle(window, literal)
            offenders += sweep_stylesheets(window, stale_hexes_for(theme))
        assert not offenders, offenders

    def test_compare_stylesheets(self, qapp: QApplication, clean_settings: QSettings) -> None:
        from app.ui_compare.window import CompareWindow

        window = CompareWindow()
        offenders: list[str] = []
        for literal in ("high-contrast", "dark"):
            theme = _toggle(window, literal)
            offenders += sweep_stylesheets(window, stale_hexes_for(theme))
        assert not offenders, offenders

    def test_compare_stylesheets_after_pane_replacement(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """Widget-lifecycle metamorphic case: rebuild a pane, then toggle —
        the fresh widget tree must obey the same no-residue contract."""
        from app.ui_compare.window import CompareWindow
        from app.ui_shared.design_system import MIDNIGHT as _MID

        window = CompareWindow()
        window.apply_theme("dark")
        window._view._replace_visualizer(window._view._left, "Quick Sort")
        assert _MID.accent in window._view._left.visualizer.styleSheet()
        offenders: list[str] = []
        for literal in ("high-contrast", "dark"):
            theme = _toggle(window, literal)
            offenders += sweep_stylesheets(window, stale_hexes_for(theme))
        assert not offenders, offenders

    def test_suite_rich_text(self, qapp: QApplication, clean_settings: QSettings) -> None:
        # Was strict-xfail (legend bug, codex W2-r2 #2); Wave 3's legend chips
        # fixed it — XPASS witnessed at integration, marker retired.
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        offenders: list[str] = []
        for literal in ("high-contrast", "dark"):
            theme = _toggle(window, literal)
            offenders += sweep_rich_text(window, stale_hexes_for(theme))
        assert not offenders, offenders

    def test_compare_rich_text(self, qapp: QApplication, clean_settings: QSettings) -> None:
        # Was strict-xfail (same legend bug via compare detail panels); fixed
        # by Wave 3 — XPASS witnessed at integration, marker retired.
        from app.ui_compare.window import CompareWindow

        window = CompareWindow()
        offenders: list[str] = []
        for literal in ("high-contrast", "dark"):
            theme = _toggle(window, literal)
            offenders += sweep_rich_text(window, stale_hexes_for(theme))
        assert not offenders, offenders


# --------------------------------------------------- viz cfg tracks theme ---


class TestVizConfigTracksTheme:
    def test_every_visualizer_cfg_matches_preset_after_toggle(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        from app.core.base import THEME_PRESETS, AlgorithmVisualizerBase
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        for literal in ("high-contrast", "dark"):
            window.apply_theme(literal)
            for viz in window.findChildren(AlgorithmVisualizerBase):
                for key, value in THEME_PRESETS[literal]["cfg"].items():
                    assert getattr(viz.cfg, key) == value, (literal, key)


# ---------------------------------------------------- Wave-3 structural pins


class TestWave3Structure:
    def test_exactly_one_visualizer_instance(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """Wave-3 contract: the 13-tab window collapsed to ONE visualizer +
        sidebar. A second instance appearing again = architectural regression."""
        from app.core.base import AlgorithmVisualizerBase
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        assert len(window.findChildren(AlgorithmVisualizerBase)) == 1

    def test_selected_algo_persistence_discipline(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """single/selected_algo only ever stores registry keys; switching keeps
        the dataset (the apples-to-apples teaching contract)."""
        from app.algos.registry import REGISTRY
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        before = list(window.viz._initial_array)
        window.select_algorithm("Merge Sort")
        assert clean_settings.value("single/selected_algo") in REGISTRY
        assert clean_settings.value("single/selected_algo") == "Merge Sort"
        assert list(window.viz._initial_array) == before


# ------------------------------------------------------- hex-literal ratchet


# Files allowed to contain color hex literals, with a ceiling (ratchet: counts
# may only shrink). Wave 4 S1.6 shrank this map to design_system.py ALONE:
#   * app_icon.py gradient -> MIDNIGHT.accent_active/accent_hover (identical values)
#   * base.py legend_fg fallback -> theme.text_secondary token
#   * flip_card.py already used the COLORS token dict (0 literals)
HEX_ALLOWLIST: dict[str, int | None] = {
    "app/ui_shared/design_system.py": None,  # the single sanctioned owner
}
HEX_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")


class TestHexLiteralRatchet:
    def test_no_new_color_literals_outside_allowlist(self) -> None:
        violations: list[str] = []
        for path in sorted(SRC_ROOT.rglob("*.py")):
            rel = path.relative_to(SRC_ROOT).as_posix()
            count = len(HEX_RE.findall(path.read_text(encoding="utf-8")))
            if count == 0:
                continue
            if rel not in HEX_ALLOWLIST:
                violations.append(f"{rel}: {count} hex literal(s), not allowlisted")
            else:
                cap = HEX_ALLOWLIST[rel]
                if cap is not None and count > cap:
                    violations.append(f"{rel}: {count} hex literal(s) > ratchet cap {cap}")
        assert not violations, violations
