from __future__ import annotations

import sys
from collections.abc import Callable
from typing import cast

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSettings,
    QSize,
    Qt,
    QTimer,
)
from PyQt6.QtGui import (
    QColor,
    QEnterEvent,
    QFont,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QShowEvent,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.algos.registry import load_all_algorithms
from app.ui_shared.app_icon import build_app_icon
from app.ui_shared.constants import APP_NAME, ORG_NAME
from app.ui_shared.design_system import Theme, theme_for_settings
from app.ui_shared.marquee import SortingMarquee
from app.ui_shared.professional_theme import apply_app_theme
from app.ui_shared.settings import adopt_domain_settings, has_session, set_app_identity

load_all_algorithms()

_VALID_THEME_LITERALS = {"dark", "high-contrast"}

# Chrome glyphs are QPainter-drawn token pixmaps (the app_icon.py technique),
# never emoji/font glyphs (§S1.8b-3): a crisp 2x pixmap, setDevicePixelRatio(2),
# drawn in logical 22px coordinates, tinted text_secondary.
_GLYPH_LOGICAL = 22
_GLYPH_SCALE = 2


def _make_token_pixmap(draw: Callable[[QPainter], None]) -> QPixmap:
    # A DPR-2 pixmap's painter already maps device-independent (logical)
    # coordinates onto the 2x device buffer, so `draw` works in logical 22px
    # space directly — adding an explicit scale would double-map it off-canvas.
    pixmap = QPixmap(_GLYPH_LOGICAL * _GLYPH_SCALE, _GLYPH_LOGICAL * _GLYPH_SCALE)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(_GLYPH_SCALE)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    draw(painter)
    painter.end()
    return pixmap


def _bars_glyph(color: str) -> QPixmap:
    """Single Explorer mark: three vertical bars (widths 4px, heights 10/16/22,
    gaps 3) on a shared baseline (§S1.8b-3)."""

    def draw(painter: QPainter) -> None:
        for x, height in ((2, 10), (9, 16), (16, 22)):
            painter.fillRect(QRect(x, _GLYPH_LOGICAL - height, 4, height), QColor(color))

    return _make_token_pixmap(draw)


def _arrows_glyph(color: str) -> QPixmap:
    """Compare Lab mark: two horizontal arrows (top -> right, bottom -> left),
    3px shafts (§S1.8b-3)."""

    def draw(painter: QPainter) -> None:
        pen = QPen(QColor(color))
        pen.setWidthF(3.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        # top arrow, pointing right
        painter.drawLine(QPointF(3, 8), QPointF(18, 8))
        painter.drawLine(QPointF(18, 8), QPointF(14, 5))
        painter.drawLine(QPointF(18, 8), QPointF(14, 11))
        # bottom arrow, pointing left
        painter.drawLine(QPointF(19, 15), QPointF(4, 15))
        painter.drawLine(QPointF(4, 15), QPointF(8, 12))
        painter.drawLine(QPointF(4, 15), QPointF(8, 18))

    return _make_token_pixmap(draw)


def _theme_glyph(color: str) -> QPixmap:
    """Theme toggle mark: a 20px circle, left half filled, 1.5px outline
    (§S1.8b-3)."""

    def draw(painter: QPainter) -> None:
        rect = QRectF(1.0, 1.0, 20.0, 20.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawPie(rect, 90 * 16, 180 * 16)  # left semicircle
        pen = QPen(QColor(color))
        pen.setWidthF(1.5)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(rect)

    return _make_token_pixmap(draw)


_CARD_GLYPHS: dict[str, Callable[[str], QPixmap]] = {
    "bars": _bars_glyph,
    "arrows": _arrows_glyph,
}


class ModeCard(QFrame):
    """A launcher card advertising one of the two workspace modes.

    The card frame (background / border / radius / hover border) is styled by
    the global ``QFrame#modeCard`` rules in the app stylesheet; this widget only
    toggles the dynamic ``hover`` property and manages a hover drop shadow.
    """

    def __init__(
        self,
        glyph_kind: str,
        title: str,
        description: str,
        on_open: Callable[[], None],
        theme: Theme,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_open = on_open
        self._glyph_kind = glyph_kind
        self.setObjectName("modeCard")
        self.setProperty("hover", "false")
        self.setFixedSize(300, 190)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        # Painted token pixmap, not a font glyph (§S1.8b-3); recolored in
        # apply_palette so the theme toggle re-tints it.
        self._glyph_label = QLabel()
        self._glyph_label.setFixedHeight(_GLYPH_LOGICAL)
        self._glyph_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self._glyph_label)

        title_label = QLabel(title)
        title_font = QFont()
        title_font.setPixelSize(16)
        title_font.setWeight(QFont.Weight.DemiBold)
        title_label.setFont(title_font)
        title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(title_label)

        self._description = QLabel(description)
        self._description.setWordWrap(True)
        self._description.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self._description)

        layout.addStretch(1)

        open_row = QHBoxLayout()
        open_row.setContentsMargins(0, 0, 0, 0)
        open_row.addStretch(1)
        self._open_label = QLabel("Open →")
        self._open_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        open_row.addWidget(self._open_label)
        layout.addLayout(open_row)

        self.apply_palette(theme)

    def apply_palette(self, theme: Theme) -> None:
        """Recolor the theme-dependent labels + repaint the glyph pixmap in the
        active ``text_secondary`` (frame colors come from the sheet)."""
        self._description.setStyleSheet(f"color: {theme.text_secondary};")
        self._open_label.setStyleSheet(f"color: {theme.text_muted};")
        self._glyph_label.setPixmap(_CARD_GLYPHS[self._glyph_kind](theme.text_secondary))

    def _set_hover(self, hovering: bool) -> None:
        self.setProperty("hover", "true" if hovering else "false")
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)
        if hovering:
            effect = QGraphicsDropShadowEffect(self)
            effect.setBlurRadius(24)
            shadow = QColor(0, 0, 0)
            shadow.setAlphaF(0.35)
            effect.setColor(shadow)
            effect.setOffset(0, 4)
            self.setGraphicsEffect(effect)
        else:
            self.setGraphicsEffect(None)

    def enterEvent(self, event: QEnterEvent | None) -> None:
        self._set_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent | None) -> None:
        self._set_hover(False)
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if event is not None and event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent | None) -> None:
        if (
            event is not None
            and event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self._on_open()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is not None and event.key() in (
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
            Qt.Key.Key_Space,
        ):
            self._on_open()
            return
        super().keyPressEvent(event)


class LauncherWindow(QMainWindow):
    """Landing window offering the Single Explorer and Compare Lab modes."""

    # Developer-credit spec pins (§S1.9b).
    CREDIT_TEXT = "Developed by Justin Guida"
    CREDIT_ANIM_MS = 600
    CREDIT_DELAY_MS = 400
    CREDIT_RISE_PX = 8

    # ModeCard staggered entrance (§S1.10c): both cards fade opacity 0->1 and
    # rise CARD_RISE_PX (OutCubic); card 2 begins CARD_STAGGER_MS after card 1,
    # once per launch via the same showEvent guard as the credit.
    CARD_ANIM_MS = 450
    CARD_DELAY_MS = 150
    CARD_STAGGER_MS = 120
    CARD_RISE_PX = 10

    def __init__(self) -> None:
        super().__init__()
        self._settings = QSettings(ORG_NAME, APP_NAME)
        self.setWindowTitle("Sorting Algorithm Visualizer")
        self.setMinimumSize(900, 620)

        self._theme_literal = self._read_theme_literal()
        self._theme = theme_for_settings(self._theme_literal)
        self._child_window: QMainWindow | None = None

        central = QWidget(self)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.addStretch(1)

        column = QWidget()
        column.setMaximumWidth(760)
        col = QVBoxLayout(column)
        col.setContentsMargins(48, 40, 48, 28)
        col.setSpacing(24)

        # Optically center the hero block in whatever vertical space the
        # window offers (fullscreen included): 2:3 stretch above/below keeps
        # it slightly above true center; the footer stays pinned at bottom.
        col.addStretch(2)

        self._marquee = SortingMarquee(self._theme)
        col.addWidget(self._marquee)

        # Developer credit, centered directly under the marquee. Rich text so
        # the name segment carries theme.op_shift live (re-resolved on toggle in
        # _apply_local_palette). Entrance animation built (parented) now, started
        # 400ms after the first show (§S1.9b).
        self._credit_label = QLabel()
        self._credit_label.setObjectName("credit")
        self._credit_label.setTextFormat(Qt.TextFormat.RichText)
        self._credit_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        # Doc caveat: QGraphicsOpacityEffect defaults to 0.7 — seed 0.0 so the
        # credit stays hidden through the 400ms pre-start delay (no 70% flash).
        self._credit_effect = QGraphicsOpacityEffect(self._credit_label)
        self._credit_effect.setOpacity(0.0)
        self._credit_label.setGraphicsEffect(self._credit_effect)
        # Object ownership (animation-overview): the group MUST be parent-owned
        # or PyQt garbage-collects it and the entrance never plays.
        self._credit_anim = QParallelAnimationGroup(self._credit_label)
        fade = QPropertyAnimation(self._credit_effect, b"opacity", self._credit_anim)
        fade.setDuration(self.CREDIT_ANIM_MS)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._credit_rise = QPropertyAnimation(self._credit_label, b"pos", self._credit_anim)
        self._credit_rise.setDuration(self.CREDIT_ANIM_MS)
        self._credit_rise.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._credit_anim.addAnimation(fade)
        self._credit_anim.addAnimation(self._credit_rise)
        self._credit_started = False
        col.addWidget(self._credit_label)

        title = QLabel("Sorting Algorithm Visualizer")
        title.setObjectName("heading")
        col.addWidget(title)

        self._subtitle = QLabel(
            "A deterministic, step-accurate playground for exploring "
            "classic sorting algorithms."
        )
        self._subtitle.setWordWrap(True)
        col.addWidget(self._subtitle)

        self._single_card = ModeCard(
            "bars",
            "Single Explorer",
            "Step through 13 algorithms with narration, scrubbing, and exports.",
            self._launch_single,
            self._theme,
        )
        self._compare_card = ModeCard(
            "arrows",
            "Compare Lab",
            "Race two algorithms side by side on identical data.",
            self._launch_compare,
            self._theme,
        )
        cards = QHBoxLayout()
        cards.setContentsMargins(0, 0, 0, 0)
        cards.addStretch(1)
        cards.addWidget(self._single_card)
        cards.addSpacing(24)
        cards.addWidget(self._compare_card)
        cards.addStretch(1)
        col.addLayout(cards)
        self._column = col

        # Staggered ModeCard entrance (§S1.10c). Per-card QGraphicsOpacityEffect
        # seeded 0.0 (the effect defaults to 0.7 — doc caveat, else the cards
        # flash before the delayed start) + a QParallelAnimationGroup PARENTED to
        # its card (an unparented group is GC'd and the entrance silently never
        # plays — animation-overview object-ownership rule). Order = single, then
        # compare; started once, staggered, from showEvent.
        self._card_effects: list[QGraphicsOpacityEffect] = []
        self._card_anims: list[QParallelAnimationGroup] = []
        self._card_rises: list[QPropertyAnimation] = []
        for card in (self._single_card, self._compare_card):
            effect = QGraphicsOpacityEffect(card)
            effect.setOpacity(0.0)
            card.setGraphicsEffect(effect)
            group = QParallelAnimationGroup(card)
            fade = QPropertyAnimation(effect, b"opacity", group)
            fade.setDuration(self.CARD_ANIM_MS)
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.setEasingCurve(QEasingCurve.Type.OutCubic)
            rise = QPropertyAnimation(card, b"pos", group)
            rise.setDuration(self.CARD_ANIM_MS)
            rise.setEasingCurve(QEasingCurve.Type.OutCubic)
            group.addAnimation(fade)
            group.addAnimation(rise)
            group.finished.connect(self._place_content)
            self._card_effects.append(effect)
            self._card_anims.append(group)
            self._card_rises.append(rise)
        self._cards_started = False

        col.addStretch(3)
        col.addLayout(self._build_footer())

        root.addWidget(column)
        root.addStretch(1)
        self.setCentralWidget(central)

        self._apply_local_palette(self._theme)

    def _read_theme_literal(self) -> str:
        stored = self._settings.value("ui/theme", "dark")
        if isinstance(stored, bytes):
            stored = stored.decode()
        literal = str(stored)
        return literal if literal in _VALID_THEME_LITERALS else "dark"

    def _build_footer(self) -> QHBoxLayout:
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)

        self._resume_button = QPushButton("Resume last session")
        self._resume_button.setFlat(True)
        self._resume_button.clicked.connect(self._launch_single)
        self._resume_button.setVisible(has_session(self._settings))
        footer.addWidget(self._resume_button)

        footer.addStretch(1)

        # Icon-only painted theme toggle (§S1.8b-3 / §S1.9c); the pixmap is set
        # in _apply_local_palette so it re-tints with the theme.
        self._theme_toggle = QToolButton()
        self._theme_toggle.setIconSize(QSize(_GLYPH_LOGICAL, _GLYPH_LOGICAL))
        self._theme_toggle.setAutoRaise(True)
        self._theme_toggle.setToolTip("Toggle theme")
        self._theme_toggle.clicked.connect(self._toggle_theme)
        footer.addWidget(self._theme_toggle)

        footer.addSpacing(12)

        app = QApplication.instance()
        version = app.applicationVersion() if app is not None else ""
        self._version_label = QLabel(f"v{version}" if version else "")
        self._version_label.setObjectName("caption")
        footer.addWidget(self._version_label)

        return footer

    def _apply_local_palette(self, theme: Theme) -> None:
        self._subtitle.setStyleSheet(f"color: {theme.text_secondary};")
        self._single_card.apply_palette(theme)
        self._compare_card.apply_palette(theme)
        # Credit colors re-resolve via the label text ONLY — never re-install or
        # swap the opacity effect on theme change (doc caveat 4, §S1.9b).
        self._render_credit(theme)
        self._theme_toggle.setIcon(QIcon(_theme_glyph(theme.text_secondary)))

    def _render_credit(self, theme: Theme) -> None:
        """Rich-text credit: 'Developed by ' in text_secondary + the name in
        theme.op_shift (semibold). No hex literal — tokens only (§S1.9b)."""
        prefix, name = "Developed by ", "Justin Guida"
        self._credit_label.setText(
            f'<span style="color: {theme.text_secondary};">{prefix}</span>'
            f'<span style="color: {theme.op_shift}; font-weight: 600;">{name}</span>'
        )

    def showEvent(self, event: QShowEvent | None) -> None:
        super().showEvent(event)
        # Start the credit entrance ONCE, 400ms after the first show (guard).
        if not self._credit_started:
            self._credit_started = True
            QTimer.singleShot(self.CREDIT_DELAY_MS, self._start_credit_animation)
        # Staggered ModeCard entrance, ONCE (§S1.10c): card 1 at CARD_DELAY_MS,
        # card 2 CARD_STAGGER_MS later.
        if not self._cards_started:
            self._cards_started = True
            QTimer.singleShot(self.CARD_DELAY_MS, lambda: self._start_card_animation(0))
            QTimer.singleShot(
                self.CARD_DELAY_MS + self.CARD_STAGGER_MS,
                lambda: self._start_card_animation(1),
            )

    def _start_credit_animation(self) -> None:
        # The rise target is the label's laid-out position (known now that the
        # window has been shown); slide up CREDIT_RISE_PX into it.
        rest = self._credit_label.pos()
        self._credit_rise.setStartValue(QPoint(rest.x(), rest.y() + self.CREDIT_RISE_PX))
        self._credit_rise.setEndValue(rest)
        self._credit_anim.start()

    def _place_content(self) -> None:
        """Lay the column out again: an animation ends where its widget was when it began."""
        self._column.invalidate()
        self._column.activate()

    def _start_card_animation(self, index: int) -> None:
        # Rise into the card's laid-out rest position (known post-show), fading
        # opacity 0->1 in parallel. RESOLUTION (§S1.10c effect-removal caveat):
        # the design said setGraphicsEffect(None) on finish, but that C++-DELETES
        # the effect (QWidget deletes the prior effect), after which the entrance
        # pin's effect.opacity() read raises RuntimeError. So the effect is LEFT
        # installed at rest opacity 1.0 (identical to the proven credit pattern) —
        # visually a no-op — and the ModeCard hover drop-shadow reclaims the
        # single effect slot lazily on first hover (its own setGraphicsEffect
        # replaces the now-inert opacity effect). Never swap the effect on theme
        # change (§S1.9b caveat 4).
        card = (self._single_card, self._compare_card)[index]
        rise = self._card_rises[index]
        rest = card.pos()
        rise.setStartValue(QPoint(rest.x(), rest.y() + self.CARD_RISE_PX))
        rise.setEndValue(rest)
        self._card_anims[index].start()

    def _toggle_theme(self) -> None:
        new_literal = "dark" if self._theme_literal == "high-contrast" else "high-contrast"
        self._settings.setValue("ui/theme", new_literal)
        self._theme_literal = new_literal
        self._theme = theme_for_settings(new_literal)

        app = QApplication.instance()
        if app is not None:
            apply_app_theme(cast(QApplication, app), self._theme)
        self._marquee.set_theme(self._theme)
        self._apply_local_palette(self._theme)
        self._repolish()

    def _repolish(self) -> None:
        for widget in (self, self._single_card, self._compare_card):
            style = widget.style()
            if style is not None:
                style.unpolish(widget)
                style.polish(widget)

    def _launch_single(self) -> None:
        from app.ui_single.window import SuiteWindow

        self._open_child(SuiteWindow)

    def _launch_compare(self) -> None:
        from PyQt6.QtWidgets import QMessageBox

        from app.algos.registry import INFO
        from app.ui_compare.window import CompareWindow

        if not INFO:
            QMessageBox.warning(self, "Compare unavailable", "No sorting algorithms are registered.")
            return
        self._open_child(CompareWindow)

    def _open_child(self, window_cls: type[QMainWindow]) -> None:
        self.hide()
        # on_home is the pinned cross-worker contract (contract 3); the concrete
        # window classes accept it as a keyword-only argument even though the
        # QMainWindow base type does not.
        child = window_cls(on_home=self._show_home)  # type: ignore[call-arg]
        self._child_window = child
        child.show()

    def _show_home(self) -> None:
        # A child window may have toggled the theme; re-sync the launcher's
        # local palette + marquee to the stored literal before re-showing (the
        # app-wide sheet was already updated by the child's apply_theme).
        self._sync_theme_from_settings()
        self._resume_button.setVisible(has_session(self._settings))
        self.show()
        self.raise_()
        self.activateWindow()

    def _sync_theme_from_settings(self) -> None:
        literal = self._read_theme_literal()
        if literal == self._theme_literal:
            return
        self._theme_literal = literal
        self._theme = theme_for_settings(literal)
        self._marquee.set_theme(self._theme)
        self._apply_local_palette(self._theme)
        self._repolish()


def main() -> None:
    app = QApplication(sys.argv)
    set_app_identity(app)
    adopt_domain_settings()
    app.setApplicationVersion("1.1.0")
    app.setWindowIcon(build_app_icon())

    settings = QSettings(ORG_NAME, APP_NAME)
    stored = settings.value("ui/theme", "dark")
    if isinstance(stored, bytes):
        stored = stored.decode()
    apply_app_theme(app, theme_for_settings(str(stored)))

    window = LauncherWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
