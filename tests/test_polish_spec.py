"""§S1.8/§S1.9 polish-patch spec pins (designer-authored RED bank).

Process (jguida941): the DESIGNER resolves every decision against the Qt
documentation (API names verified by introspection against the installed
PyQt6), authors these pins RED, and the builder's only job is to make them
green per DESIGN-wave4.md §S1.8/§S1.9 — builders decide nothing.

Witnessed RED against f259bd8 before the build; each test names the spec
line it enforces.
"""

from __future__ import annotations

from collections.abc import Generator

import pytest
from PyQt6.QtCore import QAbstractAnimation, QSettings, QSize
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication,
    QSizePolicy,
    QStyle,
    QToolButton,
    QWidget,
)

from app.algos.registry import load_all_algorithms
from app.ui_shared.constants import APP_NAME, ORG_NAME
from app.ui_shared.design_system import MIDNIGHT, PAPER, get_theme
from app.ui_shared.professional_theme import generate_stylesheet

load_all_algorithms()


@pytest.fixture(scope="session")
def qapp() -> Generator[QApplication, None, None]:
    instance = QApplication.instance()
    app = instance if isinstance(instance, QApplication) else QApplication([])
    yield app


@pytest.fixture()
def clean_settings() -> Generator[QSettings, None, None]:
    settings = QSettings(ORG_NAME, APP_NAME)
    keys = (
        "ui/theme", "viz/last_input", "viz/preset", "viz/seed", "viz/fps",
        "viz/show_values", "single/selected_algo", "single/hud_visible",
        "main/geometry",
    )
    saved = {key: settings.value(key) for key in keys}
    yield settings
    for key, value in saved.items():
        if value is None:
            settings.remove(key)
        else:
            settings.setValue(key, value)
    settings.sync()


def _accent_fill_ratio(widget: QWidget, accent: str) -> float:
    """Fraction of widget pixels equal to the accent — a SOLID fill reads
    >0.5; border+text-only reads well under 0.35 (§S1.8c-2 metric)."""
    img = widget.grab().toImage()
    target = QColor(accent)
    total = img.width() * img.height()
    if total == 0:
        return 0.0
    hits = sum(
        1
        for x in range(0, img.width(), 2)
        for y in range(0, img.height(), 2)
        if img.pixelColor(x, y) == target
    )
    sampled = ((img.width() + 1) // 2) * ((img.height() + 1) // 2)
    return hits / max(1, sampled)


# ------------------------------------------------------ S1.8a toolbar arch --


class TestS18aToolbarArchitecture:
    def test_global_sheet_makes_toolbar_children_transparent(self) -> None:
        """S1.8a-1: type-scoped rule QToolBar QWidget { background: transparent }."""
        for theme in (MIDNIGHT, PAPER):
            sheet = generate_stylesheet(theme).replace(" ", "").lower()
            assert "qtoolbarqwidget{background:transparent" in sheet

    def test_export_and_benchmark_live_in_data_row(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.8a-2: Export ▾ + Benchmark relocate out of the toolbar."""
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        try:
            viz = window.viz
            toolbar_texts = [a.text() for a in viz.toolbar.actions()]
            assert not any("Export" in t for t in toolbar_texts)
            assert not any("Benchmark" in t for t in toolbar_texts)

            def inside_data_row(w: QWidget) -> bool:
                p = w.parentWidget()
                while p is not None:
                    if p is viz.data_row:
                        return True
                    p = p.parentWidget()
                return False

            assert inside_data_row(viz.btn_benchmark), "Benchmark must sit in the data row"
            assert inside_data_row(viz.tbtn_export), "Export ▾ must sit in the data row"
        finally:
            window.close()

    def test_load_bearing_toolbar_controls_are_plain_qactions(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """Qt-doc caveat (qtoolbar.html): off a QMainWindow, addWidget items
        vanish from the overflow popup. Ruling: every load-bearing control is
        a plain QAction (populates the extension); the FPS QWidgetAction is
        exempt by ruling (a slider in a popup is useless)."""
        from PyQt6.QtWidgets import QWidgetAction

        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        try:
            viz = window.viz
            load_bearing = [
                viz.act_to_start, viz.act_step_back, viz.act_play,
                viz.act_step_fwd, viz.act_to_end, viz.act_show_values, viz.act_hud,
            ]
            for act in load_bearing:
                assert not isinstance(act, QWidgetAction), (
                    f"{act.toolTip()}: widget-based actions drop out of the "
                    "overflow popup off-QMainWindow (documented)"
                )
        finally:
            window.close()

    def test_toolbar_spacer_exact_spec(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.8a-3: one spacer, objectName toolbarSpacer, Expanding, no visible box."""
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        try:
            spacers = [
                w
                for w in window.viz.toolbar.findChildren(QWidget)
                if w.objectName() == "toolbarSpacer"
            ]
            assert len(spacers) == 1
            policy = spacers[0].sizePolicy()
            assert policy.horizontalPolicy() == QSizePolicy.Policy.Expanding
        finally:
            window.close()


# ------------------------------------------------------- S1.8b iconography --


class TestS18bIconography:
    def test_transport_actions_are_icon_only(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.8b-1: five transport actions carry QStyle icons, no glyph text."""
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        try:
            viz = window.viz
            actions = [
                viz.act_to_start, viz.act_step_back, viz.act_play,
                viz.act_step_fwd, viz.act_to_end,
            ]
            for act in actions:
                assert not act.icon().isNull(), f"{act.toolTip()}: icon missing"
                assert act.text() == "", f"{act.toolTip()}: glyph text must be removed"
                assert act.toolTip(), "tooltips carry the words"
            # Exact identity for the idle play icon (SP_MediaPlay, per spec table).
            style = viz.style()
            assert style is not None
            expected = style.standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
            assert (
                viz.act_play.icon().pixmap(QSize(16, 16)).toImage()
                == expected.pixmap(QSize(16, 16)).toImage()
            )
        finally:
            window.close()

    def test_launcher_chrome_has_no_font_glyphs(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.8b-3: ModeCard glyphs + theme toggle are painted pixmaps, not text."""
        from PyQt6.QtWidgets import QLabel

        from app.app import LauncherWindow

        launcher = LauncherWindow()
        try:
            texts = [lbl.text() for lbl in launcher.findChildren(QLabel)]
            for glyph in ("▦", "⇄", "◐"):
                assert not any(glyph in t for t in texts), f"font glyph {glyph!r} present"
            assert not launcher._theme_toggle.icon().isNull()
            assert launcher._theme_toggle.text() == ""
        finally:
            launcher.close()


# ---------------------------------------------------------- S1.8c toggles ---


class TestS18cCheckedToggles:
    def test_compare_show_values_is_checkable_toolbutton(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.8c-1 RULING: QCheckBox converted to checkable QToolButton."""
        from app.ui_compare.window import CompareWindow

        window = CompareWindow()
        try:
            control = window._view.show_values_check
            assert isinstance(control, QToolButton)
            assert control.isCheckable()
            assert control.objectName() == "show_values_toggle"
        finally:
            window.close()

    def test_checked_toggles_never_render_solid_accent(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.8c-2: checked toggle = border+text accents only, never a fill.
        Metric: accent pixel ratio < 0.35 checked; Generate (true primary)
        must exceed 0.5 — proving the metric detects solid fills."""
        from app.ui_compare.window import CompareWindow
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        compare = CompareWindow()
        try:
            window.apply_theme("dark")
            accent = get_theme("midnight").accent
            viz = window.viz

            primary_ratio = _accent_fill_ratio(viz.btn_random, accent)
            assert primary_ratio > 0.5, (
                f"metric self-check failed: Generate ratio {primary_ratio:.2f}"
            )

            toggles: list[QWidget] = []
            for act in (viz.act_show_values, viz.act_hud):
                act.setChecked(True)
                button = viz.toolbar.widgetForAction(act)
                if button is not None:
                    toggles.append(button)
            compare._view.show_values_check.setChecked(True)
            toggles.append(compare._view.show_values_check)

            for widget in toggles:
                ratio = _accent_fill_ratio(widget, accent)
                assert ratio < 0.35, (
                    f"{widget.objectName() or type(widget).__name__} checked "
                    f"renders accent ratio {ratio:.2f} — solid fill forbidden"
                )
        finally:
            window.close()
            compare.close()


# ------------------------------------------------------------ S1.9 launcher --


class TestS19Launcher:
    def test_marquee_pacing_constants(self) -> None:
        """S1.9a + S1.8d: pinned pacing and alpha constants."""
        from app.ui_shared import marquee

        assert marquee._TICK_MS == 90
        assert marquee._HOLD_MS == 2000
        assert marquee._ACTIVE_ALPHA == 1.0
        assert marquee._IDLE_ALPHA == 0.35

    def test_credit_spec_constants_and_colors(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.9b: exact text; name colored theme.op_shift in BOTH themes."""
        from app.app import LauncherWindow

        assert LauncherWindow.CREDIT_TEXT == "Developed by Justin Guida"
        assert LauncherWindow.CREDIT_ANIM_MS == 600
        assert LauncherWindow.CREDIT_DELAY_MS == 400
        assert LauncherWindow.CREDIT_RISE_PX == 8

        clean_settings.setValue("ui/theme", "dark")
        clean_settings.sync()
        launcher = LauncherWindow()
        try:
            assert MIDNIGHT.op_shift in launcher._credit_label.text()
            launcher._toggle_theme()  # -> paper: credit re-resolves live
            assert PAPER.op_shift in launcher._credit_label.text()
            assert MIDNIGHT.op_shift not in launcher._credit_label.text()
        finally:
            launcher.close()

    def test_credit_effect_seeded_at_zero_before_start(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """Qt-doc caveat (qgraphicsopacityeffect.html): default opacity is 0.7,
        NOT 0 — unseeded, the credit flashes at 70% during the 400ms delay."""
        from app.app import LauncherWindow

        launcher = LauncherWindow()  # constructed, not shown: pre-delay state
        try:
            assert launcher._credit_effect.opacity() == 0.0
        finally:
            launcher.close()

    def test_credit_animation_is_parented_against_gc(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """Qt-doc rule (animation-overview.html 'Object ownership'): 'A
        QPropertyAnimation should always have a parent that controls its
        lifespan' — in PyQt an unparented group is garbage-collected and the
        entrance silently never plays."""
        from PyQt6.QtCore import QParallelAnimationGroup

        from app.app import LauncherWindow

        launcher = LauncherWindow()
        try:
            group = launcher._credit_anim
            assert isinstance(group, QParallelAnimationGroup)
            assert group.parent() is launcher._credit_label
        finally:
            launcher.close()

    def test_credit_animation_runs_once_then_rests(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.9b once-only proof: after delay+duration the effect rests at 1.0
        and no credit animation is Running."""
        from PyQt6.QtTest import QTest

        from app.app import LauncherWindow

        launcher = LauncherWindow()
        try:
            launcher.show()
            QTest.qWait(LauncherWindow.CREDIT_DELAY_MS + LauncherWindow.CREDIT_ANIM_MS + 600)
            effect = launcher._credit_effect
            assert effect is not None and abs(effect.opacity() - 1.0) < 1e-6
            running = [
                anim
                for anim in launcher._credit_label.findChildren(QAbstractAnimation)
                if anim.state() == QAbstractAnimation.State.Running
            ]
            assert running == [], "credit animation must run exactly once"
        finally:
            launcher.close()

    def test_footer_tucked_bottom_right(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.9c: theme toggle + version label in the right 20% at 900px width."""
        from app.app import LauncherWindow

        launcher = LauncherWindow()
        try:
            launcher.resize(900, 620)
            launcher.show()
            QApplication.processEvents()
            for widget in (launcher._theme_toggle, launcher._version_label):
                right_edge = widget.mapTo(launcher, widget.rect().topRight()).x()
                assert right_edge > 0.8 * launcher.width(), (
                    f"{widget.objectName() or type(widget).__name__} not tucked right"
                )
        finally:
            launcher.close()
