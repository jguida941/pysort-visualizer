from __future__ import annotations

import sys
from collections.abc import Callable
from typing import cast

from PyQt6.QtCore import QEvent, QSettings, Qt
from PyQt6.QtGui import QColor, QEnterEvent, QFont, QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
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
from app.ui_shared.constants import APP_DOMAIN, APP_NAME, ORG_NAME
from app.ui_shared.design_system import Theme, theme_for_settings
from app.ui_shared.marquee import SortingMarquee
from app.ui_shared.professional_theme import apply_app_theme

load_all_algorithms()

_VALID_THEME_LITERALS = {"dark", "high-contrast"}


class ModeCard(QFrame):
    """A launcher card advertising one of the two workspace modes.

    The card frame (background / border / radius / hover border) is styled by
    the global ``QFrame#modeCard`` rules in the app stylesheet; this widget only
    toggles the dynamic ``hover`` property and manages a hover drop shadow.
    """

    def __init__(
        self,
        glyph: str,
        title: str,
        description: str,
        on_open: Callable[[], None],
        theme: Theme,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_open = on_open
        self.setObjectName("modeCard")
        self.setProperty("hover", "false")
        self.setFixedSize(300, 190)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        glyph_label = QLabel(glyph)
        glyph_font = QFont()
        glyph_font.setPixelSize(28)
        glyph_label.setFont(glyph_font)
        glyph_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(glyph_label)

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
        """Recolor the theme-dependent labels (frame colors come from the sheet)."""
        self._description.setStyleSheet(f"color: {theme.text_secondary};")
        self._open_label.setStyleSheet(f"color: {theme.text_muted};")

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
            "▦",
            "Single Explorer",
            "Step through 13 algorithms with narration, scrubbing, and exports.",
            self._launch_single,
            self._theme,
        )
        self._compare_card = ModeCard(
            "⇄",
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
        has_session = self._settings.contains("viz/last_input") or self._settings.contains(
            "viz/preset"
        )
        self._resume_button.setVisible(has_session)
        footer.addWidget(self._resume_button)

        footer.addStretch(1)

        self._theme_toggle = QToolButton()
        self._theme_toggle.setText("◐")
        self._theme_toggle.setToolTip("Toggle theme")
        self._theme_toggle.clicked.connect(self._toggle_theme)
        footer.addWidget(self._theme_toggle)

        footer.addSpacing(12)

        app = QApplication.instance()
        version = app.applicationVersion() if app is not None else ""
        version_label = QLabel(f"v{version}" if version else "")
        version_label.setObjectName("caption")
        footer.addWidget(version_label)

        return footer

    def _apply_local_palette(self, theme: Theme) -> None:
        self._subtitle.setStyleSheet(f"color: {theme.text_secondary};")
        self._single_card.apply_palette(theme)
        self._compare_card.apply_palette(theme)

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
        from app.ui_compare.window import CompareWindow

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
    app.setOrganizationDomain(APP_DOMAIN)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion("0.1.0")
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
