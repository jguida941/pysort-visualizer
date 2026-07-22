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
        # Compare keys too — this file constructs CompareWindow and toggles its
        # controls, which PERSIST (codex W4-r2 REAL-BUG: the guard test wrote
        # compare/show_values into the developer's real settings).
        "compare/show_values", "compare/fps", "compare/left_algo",
        "compare/right_algo", "compare/left/hud_visible", "compare/right/hud_visible",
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
            # NOTE: the original exact-identity assertion against
            # standardIcon(SP_MediaPlay) was RETIRED by §S1.10a (designer
            # supersession: platform pixmaps are theme-blind — audit D2,
            # live-confirmed). Glyph correctness is now pinned by
            # test_transport_glyphs_are_token_painted_both_themes.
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
            for act in (viz.act_show_values, viz.act_hud, viz.act_play):
                act.setChecked(True)
                button = viz.toolbar.widgetForAction(act)
                if button is not None:
                    toggles.append(button)
            compare._view.show_values_check.setChecked(True)
            toggles.append(compare._view.show_values_check)
            # Details toggles too (codex W4-r2: guard must cover EVERY named
            # checkable, incl. checked Play and compare Details).
            for state in (compare._view._left, compare._view._right):
                state.details_button.setChecked(True)
                toggles.append(state.details_button)

            for widget in toggles:
                ratio = _accent_fill_ratio(widget, accent)
                assert ratio < 0.35, (
                    f"{widget.objectName() or type(widget).__name__} checked "
                    f"renders accent ratio {ratio:.2f} — solid fill forbidden"
                )
        finally:
            window.close()
            compare.close()


# ---------------------------------------------- slider transparency pin ------


class TestSliderTransparency:
    def test_compare_fps_slider_has_no_background_box(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """User report (live): a dark box behind the compare FPS slider. Same
        disease as the toolbar boxes — the global QWidget bg rule paints
        QSlider opaque; single mode was cured by the toolbar rule, compare's
        transport card was not. Witnessed RED at 78% bg pixels. Sliders must
        be transparent (visuals live in groove/handle sub-controls; the
        handle's ring legitimately uses a little bg — hence the 10% budget)."""
        from PyQt6.QtGui import QColor

        from app.ui_compare.window import CompareWindow

        window = CompareWindow()
        try:
            window.apply_theme("dark")
            slider = window._view.fps_slider
            img = slider.grab().toImage()
            bg = QColor(MIDNIGHT.bg)
            total = img.width() * img.height()
            bg_px = sum(
                1
                for x in range(img.width())
                for y in range(img.height())
                if img.pixelColor(x, y) == bg
            )
            assert bg_px / total < 0.10, (
                f"opaque bg box behind compare fps slider: {100 * bg_px / total:.0f}%"
            )
        finally:
            window.close()


# ------------------------------------------------- crash-hook hygiene pin ----


class TestCrashHookHygiene:
    def test_keyboard_interrupt_is_not_treated_as_a_crash(
        self, qapp: QApplication, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Ctrl+C is a user action: the excepthook must hand KeyboardInterrupt
        to Python's default handler — no 'Uncaught exception' log, no modal
        error dialog (user report: ^C produced a logged traceback + Qt
        recursive-repaint warning)."""
        import logging
        import sys

        from app.core import base as base_mod

        base_mod._install_crash_hook()
        try:
            fake = KeyboardInterrupt()
            with caplog.at_level(logging.ERROR, logger="sorting_viz"):
                # Default excepthook prints to stderr; swallow that.
                real_stderr = sys.stderr
                try:
                    from io import StringIO

                    sys.stderr = StringIO()
                    sys.excepthook(KeyboardInterrupt, fake, None)
                finally:
                    sys.stderr = real_stderr
            crash_logs = [r for r in caplog.records if "Uncaught exception" in r.getMessage()]
            assert crash_logs == [], "KeyboardInterrupt logged as a crash"
        finally:
            sys.excepthook = sys.__excepthook__


# ---------------------------------------------- S1.8c-3 heading ruling pin ---


class TestS18cHeadingRuling:
    def test_category_heading_height_is_pinned(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.8c-3 ruling made EXECUTABLE (codex W4-r2: the doc claimed the
        ruling but no pin enforced it): headings are 26px by decision, exempt
        from the 40px row rule."""
        from app.ui_single.window import SidebarDelegate, SuiteWindow

        assert SidebarDelegate.HEADING_HEIGHT == 26
        window = SuiteWindow()
        try:
            sidebar = window._sidebar
            model = sidebar.model()
            assert model is not None
            delegate = sidebar.itemDelegate()
            assert isinstance(delegate, SidebarDelegate)
            for i in range(sidebar.topLevelItemCount()):
                idx = model.index(i, 0)
                option = sidebar.viewOptions() if hasattr(sidebar, "viewOptions") else None
                from PyQt6.QtWidgets import QStyleOptionViewItem

                opt = option or QStyleOptionViewItem()
                hint = delegate.sizeHint(opt, idx)
                assert hint.height() == SidebarDelegate.HEADING_HEIGHT, (
                    f"category {sidebar.topLevelItem(i).text(0)!r} height "
                    f"{hint.height()} != {SidebarDelegate.HEADING_HEIGHT}"
                )
                # Child rows keep the 40px pin (Wave-4 §S1.7a).
                child_idx = model.index(0, 0, idx)
                if child_idx.isValid():
                    assert delegate.sizeHint(opt, child_idx).height() == delegate.ROW_HEIGHT
        finally:
            window.close()


# ------------------------------------------------- S1.10 repaint + resize ----


class TestS110ToolbarRepaintAndSizing:
    def test_transport_glyphs_are_token_painted_both_themes(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.10a-1: glyph pixels come from theme.text (adapts on toggle) —
        platform standardIcon pixmaps do NOT adapt (audit D2, live-confirmed)."""
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        try:
            for literal, theme_name in (("dark", "midnight"), ("high-contrast", "paper")):
                window.apply_theme(literal)
                glyph = QColor(get_theme(theme_name).text)
                img = window.viz.act_play.icon().pixmap(QSize(16, 16)).toImage()
                found = any(
                    img.pixelColor(x, y) == glyph
                    for x in range(img.width())
                    for y in range(img.height())
                )
                assert found, f"{literal}: play glyph not painted in theme.text"
        finally:
            window.close()

    def test_transport_buttons_flat_at_rest(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.10a-2: no outlined-pill box around idle icon buttons — zero
        border-token pixels on the unchecked, unhovered play button."""
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        try:
            window.apply_theme("dark")
            theme = get_theme("midnight")
            button = window.viz.toolbar.widgetForAction(window.viz.act_play)
            assert button is not None
            img = button.grab().toImage()
            box_colors = {QColor(theme.border).rgb(), QColor(theme.border_strong).rgb()}
            offenders = sum(
                1
                for x in range(img.width())
                for y in range(img.height())
                if img.pixelColor(x, y).rgb() in box_colors
            )
            assert offenders == 0, f"{offenders} border-box pixels on an idle icon button"
        finally:
            window.close()

    def test_minimum_window_and_elastic_fps(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.10b: window floor 980x640; FPS slider Expanding, 120..240."""
        from app.ui_single.window import SuiteWindow

        window = SuiteWindow()
        try:
            assert window.minimumWidth() >= 980 and window.minimumHeight() >= 640
            slider = window.viz.sld_fps
            assert slider.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding
            assert slider.minimumWidth() >= 120 and slider.maximumWidth() == 240
        finally:
            window.close()

    def test_card_entrance_pins(
        self, qapp: QApplication, clean_settings: QSettings
    ) -> None:
        """S1.10c: staggered card entrance — constants, seeded effects, parented
        groups (both doc caveats), once-only rest at full opacity."""
        from PyQt6.QtCore import QParallelAnimationGroup
        from PyQt6.QtTest import QTest

        from app.app import LauncherWindow

        assert LauncherWindow.CARD_ANIM_MS == 450
        assert LauncherWindow.CARD_DELAY_MS == 150
        assert LauncherWindow.CARD_STAGGER_MS == 120
        assert LauncherWindow.CARD_RISE_PX == 10

        launcher = LauncherWindow()
        try:
            cards = (launcher._single_card, launcher._compare_card)
            assert len(launcher._card_anims) == 2
            for group, card in zip(launcher._card_anims, cards, strict=True):
                assert isinstance(group, QParallelAnimationGroup)
                assert group.parent() is card
            for effect in launcher._card_effects:
                assert effect.opacity() == 0.0  # seeded pre-show (0.7 caveat)

            launcher.show()
            settle = (
                LauncherWindow.CARD_DELAY_MS
                + LauncherWindow.CARD_STAGGER_MS
                + LauncherWindow.CARD_ANIM_MS
                + 600
            )
            QTest.qWait(settle)
            for effect in launcher._card_effects:
                assert abs(effect.opacity() - 1.0) < 1e-6
            for group in launcher._card_anims:
                assert group.state() != QAbstractAnimation.State.Running
        finally:
            launcher.close()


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
