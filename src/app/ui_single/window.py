from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QModelIndex, QRect, QSettings, QSize, Qt
from PyQt6.QtGui import QAction, QCloseEvent, QColor, QFont, QPainter, QPalette
from PyQt6.QtWidgets import (
    QApplication,
    QDockWidget,
    QMainWindow,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from app.algos.registry import INFO, REGISTRY, AlgoInfo, load_all_algorithms
from app.core.base import AlgorithmVisualizerBase
from app.ui_shared.constants import APP_NAME, ORG_NAME
from app.ui_shared.debug_panel import DebugPanel
from app.ui_shared.design_system import Theme, get_theme, theme_for_settings
from app.ui_shared.professional_theme import apply_app_theme

# Wave 3 boots by indexing INFO[selected]; direct construction before app.app
# ran must not crash on an empty registry (review finding #5; parity with
# ui_compare/window.py which has done this since compare existed).
load_all_algorithms()

# Sidebar categories (Wave 3 §1). Order is fixed; children are sorted by key.
_CATEGORY_ORDER = ("Comparison", "Non-comparison", "Hybrid")
_DEFAULT_ALGO = "Bubble Sort"


def _category_for(info: AlgoInfo) -> str:
    """Derive the sidebar category from AlgoInfo (Wave 3 §1)."""
    if info.name == "Timsort Trace":
        return "Hybrid"
    if not info.comparison:
        return "Non-comparison"
    return "Comparison"


class SidebarDelegate(QStyledItemDelegate):
    """Primer-style ActionList rows (Wave 4 §S1.7a).

    The whole row is the control; complexity is PASSIVE right-aligned monospace
    text in ONE color (``text_secondary``) — the success/error pills are gone
    (O(n²) is not an error, O(n log n) is not a success). Selected rows get a
    quiet ``list_selected`` wash plus a 3px ``accent`` left indicator bar
    (replacing the big blue block); hover gets a subtle ``list_hover`` wash.
    Colors resolve at paint time via ``get_theme`` so a theme toggle repaints.

    The spec (tests/test_sidebar_spec.py) pins the constants below.
    """

    ROW_HEIGHT = 40
    # Category rows are HEADINGS, not action rows (§S1.8c-3 ruling): shorter by
    # decision, exempt from the 40px child-row rule. Pinned so the height is a
    # decision, not an accident (codex W4-r2 made the ruling executable).
    HEADING_HEIGHT = 26
    INDICATOR_PX = 3
    MAX_RADIUS = 6
    COMPLEXITY_TOKEN = "text_secondary"

    _NAME_PAD = 12
    _COMPLEXITY_PAD = 12

    def __init__(self, theme_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme_name = theme_name

    def set_theme_name(self, name: str) -> None:
        self._theme_name = name

    def _theme(self) -> Theme:
        return get_theme(self._theme_name)

    @staticmethod
    def format_complexity(avg: str) -> str:
        """Strip the ``O(...)`` wrapper; map ASCII ``n^2`` -> unicode ``n²`` for
        DISPLAY only (the AlgoInfo data stays ASCII)."""
        text = avg.strip()
        if text.startswith("O(") and text.endswith(")"):
            text = text[2:-1]
        return text.replace("n^2", "n²")

    def complexity_font(self, base: QFont) -> QFont:
        """The resolved monospace font for the complexity column (spec inv. 3)."""
        font = QFont(base)
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setFamily("monospace")
        font.setBold(False)
        return font

    def complexity_color(self) -> QColor:
        """The resolved ONE color for every complexity value (spec inv. 3)."""
        return QColor(getattr(self._theme(), self.COMPLEXITY_TOKEN))

    def paint(
        self, painter: QPainter | None, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        if painter is None:
            super().paint(painter, option, index)
            return
        theme = self._theme()
        key = index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(key, str) or key not in INFO:
            self._paint_category(painter, option, index, theme)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)

        # Full-row wash. Radius <= MAX_RADIUS (theme.radius_control).
        radius = min(self.MAX_RADIUS, theme.radius_control)
        if selected or hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.list_selected if selected else theme.list_hover))
            painter.drawRoundedRect(rect.adjusted(2, 1, -2, -1), radius, radius)

        # 3px accent left indicator on the selected row (fillRect -> exact pixels).
        if selected:
            bar = QRect(rect.left(), rect.top() + 4, self.INDICATOR_PX, rect.height() - 8)
            painter.fillRect(bar, QColor(theme.accent))

        # Complexity: quiet right-aligned monospace, ONE color = text_secondary.
        disp = self.format_complexity(INFO[key].complexity.get("avg", ""))
        painter.setFont(self.complexity_font(option.font))
        painter.setPen(self.complexity_color())
        comp_w = painter.fontMetrics().horizontalAdvance(disp)
        comp_rect = QRect(
            rect.right() - comp_w - self._COMPLEXITY_PAD, rect.top(), comp_w, rect.height()
        )
        painter.drawText(
            comp_rect, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight), disp
        )

        # Algorithm name (left), theme.text, elided so it never underlaps the
        # complexity text.
        name = index.data(Qt.ItemDataRole.DisplayRole) or ""
        painter.setFont(QFont(option.font))
        painter.setPen(QColor(theme.text))
        name_left = rect.left() + self._NAME_PAD
        name_right = comp_rect.left() - self._COMPLEXITY_PAD
        name_rect = QRect(name_left, rect.top(), max(0, name_right - name_left), rect.height())
        elided = painter.fontMetrics().elidedText(
            str(name), Qt.TextElideMode.ElideRight, name_rect.width()
        )
        painter.drawText(
            name_rect, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), elided
        )
        painter.restore()

    def _paint_category(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
        theme: Theme,
    ) -> None:
        # Group heading: small, letter-spaced, text_secondary, no pill; the
        # native expand arrow stays (drawn in the branch region).
        painter.save()
        painter.fillRect(option.rect, QColor(theme.surface))
        font = QFont(option.font)
        font.setBold(False)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
        size = font.pointSize()
        if size > 0:
            font.setPointSize(max(8, size - 1))
        painter.setFont(font)
        painter.setPen(QColor(theme.text_secondary))
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        painter.drawText(
            option.rect.adjusted(self._NAME_PAD, 0, -self._NAME_PAD, 0),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            str(text).upper(),
        )
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        size = super().sizeHint(option, index)
        # Child rows (UserRole = algo-key string) keep the 40px action-row pin;
        # category headings (non-string UserRole) collapse to HEADING_HEIGHT.
        if isinstance(index.data(Qt.ItemDataRole.UserRole), str):
            size.setHeight(self.ROW_HEIGHT)
        else:
            size.setHeight(self.HEADING_HEIGHT)
        return size


class SuiteWindow(QMainWindow):
    """Single-window shell: sidebar + one algorithm visualizer (Wave 3)."""

    def __init__(self, *, on_home: Callable[[], None] | None = None) -> None:
        super().__init__()
        self._on_home = on_home
        self._settings = QSettings(ORG_NAME, APP_NAME)
        self.setWindowTitle("PySort Visualizer")
        self.resize(1280, 900)
        # Resizable above, never below usable: floor the shell so the toolbar
        # row and canvas never collapse into unusable clutter (§S1.10b-1).
        self.setMinimumSize(980, 640)

        theme = self._settings.value("ui/theme", "dark")
        if isinstance(theme, bytes):
            theme = theme.decode()
        self.current_theme = theme if theme in {"dark", "high-contrast"} else "dark"

        boot_key = self._restore_selected_key()

        # ONE visualizer replaces the 13-tab QTabWidget.
        self._viz = AlgorithmVisualizerBase(algo_info=INFO[boot_key], algo_func=REGISTRY[boot_key])
        pane = getattr(self._viz, "pane", None)
        if pane is not None and hasattr(pane, "logical_elapsed_updated"):
            pane.logical_elapsed_updated.connect(lambda _t: self._viz.canvas.update())

        # Sidebar (QTreeWidget) with the complexity-pill delegate.
        self._sidebar = QTreeWidget()
        self._sidebar.setObjectName("algoSidebar")
        self._sidebar.setFixedWidth(220)
        self._sidebar.setHeaderHidden(True)
        self._sidebar.setIndentation(12)
        self._sidebar.setColumnCount(1)
        self._sidebar_delegate = SidebarDelegate(
            theme_for_settings(self.current_theme).name, self._sidebar
        )
        self._sidebar.setItemDelegate(self._sidebar_delegate)
        self._item_by_key: dict[str, QTreeWidgetItem] = {}
        self._populate_sidebar()
        self._sidebar.currentItemChanged.connect(self._on_sidebar_item_changed)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._sidebar)
        splitter.addWidget(self._viz)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setChildrenCollapsible(False)
        self.setCentralWidget(splitter)

        self._debug_dock: QDockWidget | None = None

        geometry = self._settings.value("main/geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)

        self.apply_theme(self.current_theme)
        self._build_menu()

        # Reflect the boot algorithm in the sidebar WITHOUT re-triggering a swap
        # (the viz was already constructed with boot_key).
        self._select_key_silently(boot_key)

    # ---------- construction helpers ----------

    def _restore_selected_key(self) -> str:
        stored = self._settings.value("single/selected_algo", _DEFAULT_ALGO)
        if isinstance(stored, bytes):
            stored = stored.decode()
        if isinstance(stored, str) and stored in REGISTRY:
            return stored
        if _DEFAULT_ALGO in REGISTRY:
            return _DEFAULT_ALGO
        return sorted(REGISTRY.keys())[0]

    def _populate_sidebar(self) -> None:
        buckets: dict[str, list[str]] = {cat: [] for cat in _CATEGORY_ORDER}
        for key in sorted(INFO.keys()):
            buckets[_category_for(INFO[key])].append(key)
        for category in _CATEGORY_ORDER:
            keys = buckets.get(category) or []
            if not keys:
                continue
            cat_item = QTreeWidgetItem([category])
            cat_item.setFlags(cat_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            font = cat_item.font(0)
            font.setBold(True)
            cat_item.setFont(0, font)
            self._sidebar.addTopLevelItem(cat_item)
            for key in keys:  # already sorted by registry key
                child = QTreeWidgetItem([INFO[key].name])
                child.setData(0, Qt.ItemDataRole.UserRole, key)
                cat_item.addChild(child)
                self._item_by_key[key] = child
            cat_item.setExpanded(True)

    # ---------- selection ----------

    def _on_sidebar_item_changed(
        self, current: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None
    ) -> None:
        if current is None:
            return
        key = current.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(key, str):
            return  # category row -> ignore
        self._viz.set_algorithm(key, keep_dataset=True)
        self._settings.setValue("single/selected_algo", key)

    def _select_key_silently(self, key: str) -> None:
        item = self._item_by_key.get(key)
        if item is None:
            return
        self._sidebar.blockSignals(True)
        self._sidebar.setCurrentItem(item)
        self._sidebar.blockSignals(False)

    def select_algorithm(self, key: str) -> None:
        """Public helper (tests/automation): select an algorithm by registry key.

        Drives the sidebar selection, which swaps the single visualizer.
        """
        item = self._item_by_key.get(key)
        if item is not None:
            self._sidebar.setCurrentItem(item)

    @property
    def viz(self) -> AlgorithmVisualizerBase:
        """The single hosted visualizer."""
        return self._viz

    # ---------- theming ----------

    def apply_theme(self, theme: str) -> None:
        self.current_theme = theme if theme in {"dark", "high-contrast"} else "dark"
        self._settings.setValue("ui/theme", self.current_theme)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_app_theme(app, theme_for_settings(self.current_theme))

        if hasattr(self, "theme_action"):
            self.theme_action.blockSignals(True)
            self.theme_action.setChecked(self.current_theme == "high-contrast")
            self.theme_action.blockSignals(False)

        # Sidebar chrome now lives in the global app sheet
        # (QTreeWidget#algoSidebar, migrated in Wave 4). Here we only retint the
        # delegate and neutralise the native selection highlight to the quiet
        # list_selected wash, so the delegate owns every row state and the "big
        # blue block" cannot appear (§S1.7a). Colors resolve at paint time.
        tokens = theme_for_settings(self.current_theme)
        palette = self._sidebar.palette()
        palette.setColor(QPalette.ColorRole.Highlight, QColor(tokens.list_selected))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(tokens.text))
        self._sidebar.setPalette(palette)
        self._sidebar_delegate.set_theme_name(tokens.name)
        viewport = self._sidebar.viewport()
        if viewport is not None:
            viewport.update()

        # Propagate the legacy key to the now-single visualizer.
        self._viz.apply_theme(self.current_theme)

    # ---------- menu ----------

    def _build_menu(self) -> None:
        menu_bar = self.menuBar()
        if menu_bar is None:
            return
        view_menu = menu_bar.addMenu("&View")
        if view_menu is None:
            return
        if self._on_home is not None:
            home_action = QAction("Home", self)
            home_action.setStatusTip("Return to the launcher")
            home_action.triggered.connect(self._go_home)
            view_menu.addAction(home_action)
            view_menu.addSeparator()
        self.theme_action = QAction("High Contrast Mode", self)
        self.theme_action.setCheckable(True)
        self.theme_action.setChecked(self.current_theme == "high-contrast")
        self.theme_action.setStatusTip("Toggle a light, high-contrast theme for accessibility")
        self.theme_action.toggled.connect(self._on_theme_toggled)
        view_menu.addAction(self.theme_action)

        self.debug_action = QAction("Show Debug Panel", self)
        self.debug_action.setCheckable(True)
        self.debug_action.toggled.connect(self._toggle_debug_panel)
        view_menu.addAction(self.debug_action)

    def _on_theme_toggled(self, checked: bool) -> None:
        self.apply_theme("high-contrast" if checked else "dark")

    def _go_home(self) -> None:
        if self._on_home is not None:
            self._on_home()
        self.close()

    # ---------- debug dock (wired ONCE to the single viz) ----------

    def _toggle_debug_panel(self, show: bool) -> None:
        if show:
            self._ensure_debug_dock()
            if self._debug_dock is not None:
                self._debug_dock.show()
        elif self._debug_dock is not None:
            self._debug_dock.hide()

    def _ensure_debug_dock(self) -> None:
        if self._debug_dock is not None:
            return
        dock = QDockWidget("Debug", self)
        dock.setObjectName("single_debug_dock")
        dock.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )
        pane = getattr(self._viz, "pane", None)
        dock.setWidget(DebugPanel(pane) if pane is not None else QWidget())
        self._debug_dock = dock
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)

    # ---------- lifecycle ----------

    def closeEvent(self, event: QCloseEvent | None) -> None:
        self._settings.setValue("main/geometry", self.saveGeometry())
        super().closeEvent(event)
