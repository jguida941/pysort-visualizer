"""Core visualization engine and base visualizer widget.

This module contains the foundational classes for the PySort visualization system:
- AlgorithmVisualizerBase: The main widget that orchestrates algorithm visualization
- VisualizationCanvas: Qt widget that renders the array as colored bars
- VizConfig: Configuration dataclass for visualization parameters
- Supporting utilities for logging, theming, and crash handling

The AlgorithmVisualizerBase class is the heart of the application. It:
- Manages algorithm execution and step generation
- Provides play/pause/step/reset controls
- Renders the visualization using a Qt canvas
- Handles scrubbing (seeking to arbitrary steps)
- Exports visualizations to various formats (CSV, JSON, PNG, GIF)
- Manages UI state transitions and user interactions

Key Design Patterns:
- Generator-based step iteration for memory efficiency
- Checkpoint system for efficient scrubbing (periodic snapshots)
- State machine for UI button enable/disable logic
- Transport layer for decoupling playback controls

The visualizer can run in two modes:
1. Full UI mode (show_controls=True): Standalone visualizer with all controls
2. Embedded mode (show_controls=False): Canvas-only for compare view

Architecture:
    AlgorithmVisualizerBase
    ├── VisualizationCanvas (renders bars)
    ├── Pane (manages Player for playback)
    ├── Transport (exposes playback methods)
    └── UI Controls (input, presets, FPS, export, etc.)

Example:
    >>> from app.algos.registry import REGISTRY, INFO
    >>> algo_func = REGISTRY["Bubble Sort"]
    >>> algo_info = INFO["Bubble Sort"]
    >>> viz = AlgorithmVisualizerBase(algo_info, algo_func)
    >>> viz.show()  # Display the visualizer window
"""

from __future__ import annotations

import csv
import logging
import os
import random
import sys
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, fields, replace
from html import escape
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, ClassVar, get_type_hints

from PIL import Image
from PIL.ImageQt import fromqimage
from PyQt6.QtCore import (
    QPointF,
    QRect,
    QRectF,
    QSettings,
    QSignalBlocker,
    QSize,
    Qt,
    QTimer,
    pyqtSlot,
)
from PyQt6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFontDatabase,
    QHideEvent,
    QIcon,
    QKeySequence,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QPolygonF,
    QResizeEvent,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from app.algos.registry import INFO, REGISTRY, AlgoInfo
from app.core.benchmark import BENCHMARK_COLUMNS as CSV_COLUMNS
from app.core.benchmark import Measurement
from app.core.export import gif_positions, write_csv, write_gif, write_json
from app.core.run import (
    CUSTOM,
    ArrayTextError,
    Dataset,
    Run,
    format_values,
    parse_seed,
    parse_values,
)
from app.core.step import Step
from app.presets import DEFAULT_PRESET_KEY, generate_dataset, get_preset, get_presets
from app.ui_shared.benchmark import submit
from app.ui_shared.design_system import MIDNIGHT, PAPER, Theme, theme_for_settings
from app.ui_shared.pane import Pane
from app.ui_shared.pending_edit import PendingEdit
from app.ui_shared.save_path import with_ending
from app.ui_shared.seed_field import SeedField
from app.ui_shared.settings import read_int, read_text

AlgorithmFunc = Callable[[list[int]], Iterator[Step]]

# Legacy stored keys ("dark"/"high-contrast") are preserved so windows keep
# passing them to visualizers unchanged. cfg + style values are REBUILT from
# the MIDNIGHT/PAPER Theme tokens (single source of truth). The style dict is
# reduced to its live consumers only: widget_fg (metadata color), card_bg
# (metadata background), legend_fg (metadata accent).
THEME_PRESETS: dict[str, dict[str, dict[str, str]]] = {
    "dark": {
        "cfg": {
            "bg_color": MIDNIGHT.viz_bg,
            "bar_color": MIDNIGHT.bar,
            "bar_outline": MIDNIGHT.bar_outline,
            "cmp_color": MIDNIGHT.op_compare,
            "swap_color": MIDNIGHT.op_swap,
            "pivot_color": MIDNIGHT.op_pivot,
            "merge_color": MIDNIGHT.op_merge,
            "key_color": MIDNIGHT.op_key,
            "shift_color": MIDNIGHT.op_shift,
            "confirm_color": MIDNIGHT.op_confirm,
            "hud_color": MIDNIGHT.hud_text,
        },
        "style": {
            "widget_fg": MIDNIGHT.text,
            "card_bg": MIDNIGHT.surface,
            "legend_fg": MIDNIGHT.text_secondary,
        },
    },
    "high-contrast": {
        "cfg": {
            "bg_color": PAPER.viz_bg,
            "bar_color": PAPER.bar,
            "bar_outline": PAPER.bar_outline,
            "cmp_color": PAPER.op_compare,
            "swap_color": PAPER.op_swap,
            "pivot_color": PAPER.op_pivot,
            "merge_color": PAPER.op_merge,
            "key_color": PAPER.op_key,
            "shift_color": PAPER.op_shift,
            "confirm_color": PAPER.op_confirm,
            "hud_color": PAPER.hud_text,
        },
        "style": {
            "widget_fg": PAPER.text,
            "card_bg": PAPER.surface,
            "legend_fg": PAPER.text_secondary,
        },
    },
}

DEFAULT_THEME = "dark"
PRECOMPUTE_STEP_CAP = 10_000

# Toolbar width below which the bar drops to compact chrome. Measured, not
# guessed: full chrome needs ~909px and the 980px window floor leaves the bar
# ~699px, so anything under ~900 is where Show values/HUD started disappearing
# into the overflow chevron. The hysteresis band keeps a slow drag across the
# boundary from strobing the layout.
_TOOLBAR_COMPACT_W = 900
_TOOLBAR_COMPACT_HYSTERESIS = 48

# --- Transport glyphs: token-painted, theme-adapting (§S1.10a) --------------
# Platform QStyle.standardIcon media pixmaps are theme-blind (a fixed dark
# triangle on every theme — audit D2, live-confirmed), so the five transport
# marks are drawn HERE in ``theme.text`` (the launcher-icon technique: a 2x
# pixmap with setDevicePixelRatio(2), logical 16px space) and regenerated in
# ``apply_theme`` so both themes read bright-on-dark / dark-on-light.
_TRANSPORT_LOGICAL = 16
_TRANSPORT_SCALE = 2


def _transport_pixmap(draw: Callable[[QPainter], None], color: str) -> QPixmap:
    # A DPR-2 pixmap maps logical 16px coordinates onto the 32px device buffer,
    # so ``draw`` works in logical space directly (matches app_icon.py).
    pixmap = QPixmap(_TRANSPORT_LOGICAL * _TRANSPORT_SCALE, _TRANSPORT_LOGICAL * _TRANSPORT_SCALE)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(_TRANSPORT_SCALE)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    draw(painter)
    painter.end()
    return pixmap


def _tri(edge: float, tip: float) -> QPolygonF:
    """A filled triangle with a vertical base edge at ``edge`` and apex at
    ``tip`` (tip < edge points left, tip > edge points right)."""
    return QPolygonF([QPointF(edge, 3.5), QPointF(edge, 12.5), QPointF(tip, 8.0)])


def _icon_skip_back(color: str) -> QIcon:
    """|◀◀ jump-to-start: a left bar plus two left triangles."""

    def draw(p: QPainter) -> None:
        p.drawRect(QRectF(2.0, 4.0, 2.0, 8.0))
        p.drawPolygon(_tri(9.5, 5.0))
        p.drawPolygon(_tri(14.0, 9.5))

    return QIcon(_transport_pixmap(draw, color))


def _icon_seek_back(color: str) -> QIcon:
    """◀◀ step-back: two left triangles."""

    def draw(p: QPainter) -> None:
        p.drawPolygon(_tri(8.0, 3.5))
        p.drawPolygon(_tri(13.0, 8.5))

    return QIcon(_transport_pixmap(draw, color))


def _icon_play(color: str) -> QIcon:
    """▶ play: one right triangle."""

    def draw(p: QPainter) -> None:
        p.drawPolygon(QPolygonF([QPointF(4.5, 3.0), QPointF(4.5, 13.0), QPointF(13.0, 8.0)]))

    return QIcon(_transport_pixmap(draw, color))


def _icon_pause(color: str) -> QIcon:
    """▮▮ pause: two vertical bars."""

    def draw(p: QPainter) -> None:
        p.drawRect(QRectF(4.5, 3.0, 2.6, 10.0))
        p.drawRect(QRectF(9.0, 3.0, 2.6, 10.0))

    return QIcon(_transport_pixmap(draw, color))


def _icon_seek_fwd(color: str) -> QIcon:
    """▶▶ step-forward: two right triangles."""

    def draw(p: QPainter) -> None:
        p.drawPolygon(_tri(3.0, 8.0))
        p.drawPolygon(_tri(8.0, 13.0))

    return QIcon(_transport_pixmap(draw, color))


def _icon_skip_fwd(color: str) -> QIcon:
    """▶▶| jump-to-end: two right triangles plus a right bar."""

    def draw(p: QPainter) -> None:
        p.drawPolygon(_tri(2.0, 6.5))
        p.drawPolygon(_tri(6.5, 11.0))
        p.drawRect(QRectF(12.0, 4.0, 2.0, 8.0))

    return QIcon(_transport_pixmap(draw, color))


def _install_crash_hook() -> None:
    def _hook(exc_type: type[BaseException], exc: BaseException, tb: Any) -> None:
        # Ctrl+C / interpreter exit are USER actions, not crashes: hand them to
        # Python's default handler — no crash log, and critically no modal
        # dialog (a QMessageBox during an interrupted paintEvent froze the app
        # and triggered Qt's recursive-repaint warning; user report).
        if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
            sys.__excepthook__(exc_type, exc, tb)
            return
        logging.getLogger("sorting_viz").exception(
            "Uncaught exception", exc_info=(exc_type, exc, tb)
        )
        try:
            from PyQt6.QtWidgets import QApplication, QMessageBox

            if QApplication.instance() is not None:
                QMessageBox.critical(
                    None,
                    "Unexpected error",
                    "The app hit an unexpected error.\n\nCheck the log file for details.",
                )
        except Exception:
            print("Unexpected error; check logs for details.", file=sys.stderr)

    sys.excepthook = _hook


# ------------------------ Logging ------------------------


def _build_logger() -> logging.Logger:
    from pathlib import Path

    user_log_dir_func: Callable[..., str] | None
    try:
        from platformdirs import user_log_dir as _user_log_dir

        user_log_dir_func = _user_log_dir
    except ImportError:  # pragma: no cover - platformdirs is optional for runtime
        user_log_dir_func = None

    logger = logging.getLogger("sorting_viz")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    if user_log_dir_func is not None:
        log_dir = Path(user_log_dir_func("sorting-visualizer", "org.pysort"))
    else:
        log_dir = Path.cwd() / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        log_dir = Path.cwd() / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "sorting_viz.log"
    try:
        fh = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=5)
    except OSError:
        fallback_dir = Path.cwd() / "logs"
        fallback_dir.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(
            fallback_dir / "sorting_viz.log", maxBytes=1_000_000, backupCount=5
        )
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


LOGGER = _build_logger()


_install_crash_hook()

# ------------------------ Config ------------------------


_AT_LEAST_ONE = frozenset(
    {"min_n", "max_n", "default_n", "fps_min", "fps_max", "fps_default", "checkpoint_stride"}
)


@dataclass
class VizConfig:
    min_n: int = 5
    max_n: int = 200
    default_n: int = 32
    min_val: int = 1
    max_val: int = 200
    fps_min: int = 1
    fps_max: int = 60
    fps_default: int = 24
    bar_gap_px: int = 2
    padding_px: int = 10
    bg_color: str = MIDNIGHT.viz_bg
    bar_color: str = MIDNIGHT.bar
    bar_outline: str = MIDNIGHT.bar_outline
    cmp_color: str = MIDNIGHT.op_compare
    swap_color: str = MIDNIGHT.op_swap
    pivot_color: str = MIDNIGHT.op_pivot
    merge_color: str = MIDNIGHT.op_merge
    key_color: str = MIDNIGHT.op_key
    shift_color: str = MIDNIGHT.op_shift
    confirm_color: str = MIDNIGHT.op_confirm
    hud_color: str = MIDNIGHT.hud_text  # runtime value re-set from Theme.hud_text via THEME_PRESETS
    checkpoint_stride: int = 200  # snapshot frequency for scrub/reconstruct
    # The names set by the user. A theme does not replace these.
    chosen: ClassVar[frozenset[str]] = frozenset()

    @staticmethod
    def _coerce(expected_type: type[Any] | str, raw: Any) -> Any:
        name = (
            expected_type
            if isinstance(expected_type, str)
            else getattr(expected_type, "__name__", "")
        )
        if expected_type is int or name == "int":
            return int(raw)
        if expected_type is float or name == "float":
            return float(raw)
        if expected_type is bool or name == "bool":
            if isinstance(raw, str):
                return raw.strip().lower() in {"1", "true", "yes", "on"}
            return bool(raw)
        if expected_type is str or name == "str":
            return str(raw)
        return raw

    @classmethod
    def from_settings(cls, settings: QSettings | None = None) -> VizConfig:
        settings = settings or QSettings()
        overrides: dict[str, Any] = {}
        hints = get_type_hints(cls)
        for field in fields(cls):
            settings_key = f"config/{field.name}"
            if settings.contains(settings_key):
                raw = settings.value(settings_key)
            else:
                env_key = f"SORT_VIZ_{field.name.upper()}"
                raw = os.environ.get(env_key)
            if raw not in (None, ""):
                expected = hints.get(field.name, field.type)
                try:
                    overrides[field.name] = cls._checked(field.name, cls._coerce(expected, raw))
                except (TypeError, ValueError) as exc:
                    LOGGER.warning("Ignored SORT_VIZ_%s=%r: %s", field.name.upper(), raw, exc)
        config = cls(**overrides)
        config.chosen = frozenset(overrides)
        return config

    @staticmethod
    def _checked(name: str, value: Any) -> Any:
        """Refuse a value that no part of the app can work with."""
        if name.endswith("_color") and not QColor(value).isValid():
            raise ValueError("not a colour")
        if name in {"bar_gap_px", "padding_px"} and value < 0:
            raise ValueError("must not be negative")
        if name in _AT_LEAST_ONE and value < 1:
            raise ValueError("must be at least 1")
        return value


# ------------------------ Canvas ------------------------


class VisualizationCanvas(QWidget):
    def __init__(
        self,
        get_state: Callable[[], dict[str, Any]],
        cfg: VizConfig,
        parent: QWidget | None = None,
        *,
        min_height: int = 220,
    ):
        super().__init__(parent)
        self._get_state = get_state
        self._cfg = cfg
        self._show_labels = False
        # Canvas keeps the dominant splitter stretch and a hard floor so bars
        # stay readable at small window sizes: 220 single / 160 per compare
        # pane (S1.7c).
        self._min_height = min_height
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def minimumSizeHint(self) -> QSize:
        return QSize(360, self._min_height)

    def set_show_labels(self, show: bool) -> None:
        self._show_labels = show
        self.update()

    def paintEvent(self, _event: QPaintEvent | None) -> None:
        state = self._get_state()
        arr: list[int] = state["array"]
        highlights: dict[str, tuple[int, ...]] = state["highlights"]
        confirms: tuple[int, ...] = state.get("confirm", tuple())
        metrics: dict[str, Any] = state["metrics"]
        hud_visible: bool = state.get("hud_visible", True)

        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(self._cfg.bg_color))

        pen = QPen(QColor(self._cfg.bar_outline))
        pen.setCosmetic(True)
        painter.setPen(pen)

        if arr:
            w = self.width()
            h = self.height()
            n = len(arr)
            # Many bars leave no room for a gap or an outline: the bars themselves come first.
            room = w - 2 * self._cfg.padding_px
            gap = self._cfg.bar_gap_px if room // n > self._cfg.bar_gap_px + 1 else 0
            bar_w = max(1, (room - (n - 1) * gap) // n)
            outlined = bar_w > 2
            x = self._cfg.padding_px

            max_val = max(arr)
            lowest = min(0, min(arr))  # negative values are measured from the lowest one
            scale = (h - 2 * self._cfg.padding_px) / max(1, max_val - lowest)
            heights = [max(1, int((v - lowest) * scale)) for v in arr]

            base = QBrush(QColor(self._cfg.bar_color))
            cmpb = QBrush(QColor(self._cfg.cmp_color))
            swpb = QBrush(QColor(self._cfg.swap_color))
            pivb = QBrush(QColor(self._cfg.pivot_color))
            mrgb = QBrush(QColor(self._cfg.merge_color))
            keyb = QBrush(QColor(self._cfg.key_color))
            shiftb = QBrush(QColor(self._cfg.shift_color))
            confb = QBrush(QColor(self._cfg.confirm_color))

            cmp_idx = set(highlights.get("compare", ()))
            swap_idx = set(highlights.get("swap", ()))
            pivot_idx = set(highlights.get("pivot", ()))
            merge_idx = set(highlights.get("merge", ()))
            key_idx = set(highlights.get("key", ()))
            shift_idx = set(highlights.get("shift", ()))
            confirm_idx = set(confirms)
            # The bars that the current step names are painted in its legend colour.
            colour, named = state.get("focus") or ("", ())
            focus_idx = set(named)
            focus_brush = {
                "compare": cmpb,
                "swap": swpb,
                "pivot": pivb,
                "merge": mrgb,
                "key": keyb,
                "shift": shiftb,
            }.get(colour, base)

            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            for i, bar_h in enumerate(heights):
                y = h - self._cfg.padding_px - bar_h

                if i in confirm_idx:
                    brush = confb
                elif i in focus_idx:
                    brush = focus_brush
                elif i in key_idx:
                    brush = keyb
                elif i in shift_idx:
                    brush = shiftb
                elif i in swap_idx:
                    brush = swpb
                elif i in cmp_idx:
                    brush = cmpb
                elif i in pivot_idx:
                    brush = pivb
                elif i in merge_idx:
                    brush = mrgb
                else:
                    brush = base

                painter.fillRect(x, y, bar_w, bar_h, brush)

                if outlined:
                    painter.drawRect(x, y, bar_w, bar_h)
                x += bar_w + gap

            labels_auto = metrics.get("finished", False) and n <= 40
            if self._show_labels or labels_auto:
                painter.setPen(QColor(self._cfg.hud_color))
                font = painter.font()
                x = self._cfg.padding_px
                for v, bar_h in zip(arr, heights, strict=True):
                    y = h - self._cfg.padding_px - bar_h
                    text = str(v)

                    if bar_w < 8:
                        x += bar_w + gap
                        continue

                    if bar_w < 14:
                        font.setPointSize(8)
                    elif bar_w < 20:
                        font.setPointSize(9)
                    else:
                        font.setPointSize(10)
                    painter.setFont(font)
                    fm = painter.fontMetrics()
                    tw = fm.horizontalAdvance(text)
                    th = fm.ascent()

                    tx = x + max(0, (bar_w - tw) // 2)
                    ty_above = y - 2
                    ty_inside = y + th + 2
                    if ty_above - th >= 0:
                        painter.drawText(tx, ty_above, text)
                    elif bar_h > th + 4:
                        painter.drawText(tx, ty_inside, text)

                    x += bar_w + gap

        if hud_visible:
            # --- Upgraded HUD (rounded, translucent panel) ---
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(QColor(self._cfg.hud_color))
            painter.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))

            preset_key = metrics.get("preset") or "custom"
            if isinstance(preset_key, str) and preset_key != "custom":
                try:
                    preset_display = get_preset(preset_key).label
                except KeyError:
                    preset_display = preset_key
            else:
                preset_display = "Custom"
            seed_value = metrics.get("seed")
            # Only show seed if there actually is one (not None or empty)
            if seed_value not in (None, ""):
                preset_line = f"Preset: {preset_display} | Seed={seed_value}"
            else:
                preset_line = f"Preset: {preset_display}"
            hud_lines = [
                f"Algo: {metrics.get('algo','')}",
                preset_line,
                f"n={len(arr) if arr else 0} | FPS={metrics.get('fps', 0)}",
                (
                    f"Compare={metrics.get('comparisons', 0)} "
                    f"| Swaps={metrics.get('swaps', 0)} "
                    f"| Writes={metrics.get('writes', 0)}"
                ),
                f"Steps={metrics.get('step_idx', 0)}/{metrics.get('total_steps','?')}",
            ]

            fm = painter.fontMetrics()
            line_h = fm.lineSpacing()
            pad = 6
            x_text = self._cfg.padding_px
            y_text = self._cfg.padding_px

            w_text = max(fm.horizontalAdvance(s) for s in hud_lines) if hud_lines else 0
            h_text = line_h * len(hud_lines)

            bg_rect = QRect(x_text - pad, y_text - pad, w_text + pad * 2, h_text + pad * 2)

            # Panel
            panel = QColor(self._cfg.bg_color)  # the bars show through a little
            panel.setAlpha(215)
            painter.setBrush(panel)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(bg_rect, 6, 6)

            # Text
            painter.setPen(QColor(self._cfg.hud_color))
            for i, line in enumerate(hud_lines):
                # drawText baseline is at y + ascent
                painter.drawText(x_text, y_text + fm.ascent() + i * line_h, line)

        painter.end()


# ------------------------ Base Visualizer ------------------------

_EXPORT_FORMATS = {
    ".csv": "CSV (*.csv)",
    ".json": "JSON (*.json)",
    ".png": "PNG (*.png)",
    ".gif": "GIF (*.gif)",
}


def _of_run(*path: str) -> property:
    """A property of the visualizer that is stored in its current run."""
    *owners, name = path

    def owner(viz: AlgorithmVisualizerBase) -> Any:
        found: Any = viz._run
        for part in owners:
            found = getattr(found, part)
        return found

    return property(
        lambda viz: getattr(owner(viz), name),
        lambda viz, value: setattr(owner(viz), name, value),
    )


def _of_dataset(name: str) -> property:
    """The same for a fact of the run's dataset, which is replaced and never changed."""

    def write(viz: AlgorithmVisualizerBase, value: Any) -> None:
        viz._run.dataset = replace(viz._run.dataset, **{name: value})

    return property(lambda viz: getattr(viz._run.dataset, name), write)



class AlgorithmVisualizerBase(QWidget):
    """
    - Non-blocking animation using QTimer
    - Highlight persistence between ticks
    - Scrub mode via stored steps and periodic checkpoints
    - CSV export of step trace
    - Robust UI state machine
    """

    BENCHMARK_COLUMNS = CSV_COLUMNS.copy()

    title: str = "Algorithm"
    STEP_LIST_SAMPLE_RATE: int = 5
    STEP_LIST_MAX_ITEMS: int = 10_000

    # Canvas legend chips (Wave 3 §5): caption -> Theme op_* token attribute.
    LEGEND_OPS: list[tuple[str, str]] = [
        ("Compare", "op_compare"),
        ("Swap", "op_swap"),
        ("Pivot", "op_pivot"),
        ("Merge", "op_merge"),
        ("Key", "op_key"),
        ("Shift", "op_shift"),
        ("Confirm", "op_confirm"),
    ]

    @classmethod
    def benchmark_header(cls) -> list[str]:
        """Return a copy of the benchmark CSV header."""
        return list(cls.BENCHMARK_COLUMNS)

    def __init__(
        self,
        algo_info: AlgoInfo,
        algo_func: AlgorithmFunc,
        cfg: VizConfig | None = None,
        parent: QWidget | None = None,
        *,
        show_controls: bool = True,
    ) -> None:
        super().__init__(parent)
        self._settings = QSettings()
        self.cfg = cfg or VizConfig.from_settings(self._settings)
        self.algo_info = algo_info
        self.algo_func: AlgorithmFunc = algo_func
        self.title = algo_info.name
        self._show_controls = show_controls
        self._toolbar_compact = False
        self._toolbar_separators: list[QAction] = []
        stored_theme = self._settings.value("ui/theme", DEFAULT_THEME)
        if isinstance(stored_theme, bytes):
            stored_theme = stored_theme.decode()
        self._theme = stored_theme if stored_theme in THEME_PRESETS else DEFAULT_THEME
        self._theme_style = THEME_PRESETS[self._theme]["style"].copy()
        self.right_panel: QWidget | None = None
        self.legend_label: QLabel | None = None
        self.metadata_view: QTextBrowser | None = None
        self._hud_visible = True
        self._finish_timer: QTimer | None = None
        self._show_values = False
        # Ensure this widget really paints a dark background (not the parent's light gray)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        pal = self.palette()
        pal.setColor(self.backgroundRole(), QColor(self.cfg.bg_color))
        self.setPalette(pal)

        # model
        self._run = Run(Dataset(preset=DEFAULT_PRESET_KEY), self.title)
        self._next_run_number = 1
        self._listed_steps = 0
        self._confirm_progress: int = -1
        self._confirm_indices: tuple[int, ...] = ()
        self._narration_default = ""
        self._shortcuts: list[QShortcut] = []

        # UI
        self.pane = Pane(
            visualizer=self,
            step_forward=self.player_step_forward,
            step_back=self.player_step_back,
            step_index=self.player_step_index,
            total_steps=self.total_steps,
            on_finished=self._start_finish_animation,
        )
        self.transport = _VisualizerTransport(self)

        self._build_ui()
        # The text of the array field replaces the run 1.5 seconds after the last edit.
        self._edit = PendingEdit(lambda: (self.le_input.text(),), self._on_typing_paused, self)
        self._seed = SeedField(self.le_seed)
        self._rebind()
        self._install_shortcuts()
        self._restore_preferences()
        self._refresh()
        self.pane.running_changed.connect(self._sync_controls)

    # ---------- the current run, under the names used before it had an owner

    _array = _of_run("view", "array")
    _highlights = _of_run("view", "highlights")
    _comparisons = _of_run("view", "comparisons")
    _swaps = _of_run("view", "swaps")
    _writes = _of_run("view", "writes")
    _steps = _of_run("steps")
    _step_idx = _of_run("position")
    _step_source = _of_run("source")
    _benchmark_last_snapshot = _of_run("record")
    _current_preset = _of_dataset("preset")
    _current_seed = _of_dataset("seed")

    @property
    def _initial_array(self) -> list[int]:
        return list(self._run.dataset.values)

    @_initial_array.setter
    def _initial_array(self, values: list[int]) -> None:
        self._run.dataset = replace(self._run.dataset, values=tuple(values))

    @property
    def _input_debounce_timer(self) -> QTimer:
        return self._edit.timer

    # ---------- abstract

    def _generate_steps(self, arr: list[int]) -> Iterator[Step]:
        return self.algo_func(arr)

    # ---------- UI construction

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        # ---- Row 1: transport toolbar (Wave 3 §3) ----
        # NOTE: AlgorithmVisualizerBase is a QWidget (it is embedded in the
        # compare splitter), not a QMainWindow, so the toolbar is added with
        # layout.addWidget() rather than QMainWindow.addToolBar(). Everything
        # else about it matches the design (non-movable, non-floatable, 16px).
        self.toolbar = QToolBar()
        self.toolbar.setObjectName("mainToolbar")
        self.toolbar.setMovable(False)
        self.toolbar.setFloatable(False)
        self.toolbar.setIconSize(QSize(16, 16))

        # Transport actions are icon-only: token-painted glyphs in theme.text
        # (NOT the theme-blind platform standardIcon — §S1.10a supersedes the
        # §S1.8b-1 bake). Tooltips carry the words + shortcuts; the play action
        # swaps play<->pause via self._icon_play / self._icon_pause in
        # _update_ui_state and _on_play_toggled. Icons are (re)generated from the
        # active theme.text in _repaint_transport_icons(), called here and again
        # on every apply_theme so both themes read bright-on-dark / dark-on-light.
        self.act_to_start = QAction("", self)
        self.act_to_start.setToolTip("Jump to start")
        self.act_step_back = QAction("", self)
        self.act_step_back.setToolTip("Step backward (Left Arrow)")
        self.act_play = QAction("", self)
        self.act_play.setCheckable(True)
        self.act_play.setToolTip("Play / Pause (Space)")
        self.act_step_fwd = QAction("", self)
        self.act_step_fwd.setToolTip("Step forward (Right Arrow)")
        self.act_to_end = QAction("", self)
        self.act_to_end.setToolTip("Jump to end")
        self._repaint_transport_icons()

        # FPS control (reuses the existing slider + spinbox via a QWidgetAction)
        fps_holder = QWidget()
        # objectName so the global sheet can paint it transparent — otherwise it
        # draws the darker global QWidget bg over the toolbar surface on real
        # displays (S1.7c; offscreen does not reproduce). Exposed for the spec.
        fps_holder.setObjectName("fpsHolder")
        self.fps_holder = fps_holder
        fps_row = QHBoxLayout(fps_holder)
        fps_row.setContentsMargins(4, 0, 4, 0)
        fps_row.setSpacing(6)
        fps_label = QLabel("FPS:")
        fps_label.setObjectName("caption")
        self.sld_fps = QSlider(Qt.Orientation.Horizontal)
        self.sld_fps.setRange(self.cfg.fps_min, self.cfg.fps_max)
        self.sld_fps.setValue(self.cfg.fps_default)
        # Elastic: the FPS slider breathes with the window instead of leaving
        # dead right-side space, but stays within a usable 120..240px band
        # (§S1.10b-2, pinned by tests/test_polish_spec.py). Below the compact
        # threshold it hides outright rather than shrinking to a stub — the
        # spinbox beside it still shows and edits the value, so nothing is lost
        # (see _apply_toolbar_density).
        self.sld_fps.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.sld_fps.setMinimumWidth(120)
        self.sld_fps.setMaximumWidth(240)
        self.sld_fps.setToolTip("Adjust animation speed")
        self.spn_fps = QSpinBox()
        self.spn_fps.setRange(self.cfg.fps_min, self.cfg.fps_max)
        self.spn_fps.setValue(self.cfg.fps_default)
        self.spn_fps.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spn_fps.setFixedWidth(64)
        fps_row.addWidget(fps_label)
        fps_row.addWidget(self.sld_fps)
        fps_row.addWidget(self.spn_fps)
        self.act_fps = QWidgetAction(self)
        self.act_fps.setDefaultWidget(fps_holder)

        self.act_show_values = QAction("Show values", self)
        self.act_show_values.setCheckable(True)
        self.act_show_values.setToolTip("Display array values above bars")
        self.act_hud = QAction("HUD", self)
        self.act_hud.setCheckable(True)
        self.act_hud.setToolTip("Overlay the metrics HUD on the canvas")

        # Exactly one stretch spacer, objectName so the type-scoped
        # `QToolBar QWidget { background: transparent }` rule keeps it invisible
        # at every width (the old "huge dark box" was this widget painting the
        # global bg on real displays — §S1.8a-3).
        toolbar_spacer = QWidget()
        toolbar_spacer.setObjectName("toolbarSpacer")
        toolbar_spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        # Export ▾ is built here but RELOCATED into the data row (right of
        # Generate) — the QAction menu logic is unchanged (§S1.8a-2).
        self.tbtn_export = QToolButton()
        # The ▾ lives in the text; the global sheet zeroes the native
        # menu-indicator that otherwise painted an oversized chevron over the
        # button edge (S1.7c).
        self.tbtn_export.setObjectName("exportButton")
        self.tbtn_export.setText("Export ▾")
        self.tbtn_export.setToolTip("Export the current run")
        self.tbtn_export.setMinimumWidth(84)
        self.tbtn_export.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        export_menu = QMenu(self.tbtn_export)
        for label, suffix in (("CSV", ".csv"), ("JSON", ".json"), ("PNG", ".png"), ("GIF", ".gif")):
            act = export_menu.addAction(label)
            if act is not None:
                act.triggered.connect(lambda _checked=False, s=suffix: self._on_export_format(s))
        self.tbtn_export.setMenu(export_menu)

        # Toolbar keeps transport | FPS | Show values | HUD only — it now fits
        # at every sane width, so the overflow extension is a rare fallback
        # (§S1.8a-2). Export ▾ and Benchmark live in the data row below.
        self.toolbar.addAction(self.act_to_start)
        self.toolbar.addAction(self.act_step_back)
        self.toolbar.addAction(self.act_play)
        self.toolbar.addAction(self.act_step_fwd)
        self.toolbar.addAction(self.act_to_end)
        sep_transport = self.toolbar.addSeparator()
        self.toolbar.addAction(self.act_fps)
        sep_fps = self.toolbar.addSeparator()
        self.toolbar.addAction(self.act_show_values)
        self.toolbar.addAction(self.act_hud)
        self.toolbar.addWidget(toolbar_spacer)
        # Held for compact mode: separators are the first chrome to go when the
        # bar runs out of room (see _apply_toolbar_density).
        self._toolbar_separators = [s for s in (sep_transport, sep_fps) if s is not None]

        # Give the Show values text action a minimum width matching its label so
        # the overflow extension takes over cleanly (whole button -> popup)
        # instead of half-clipping/eliding the text (S1.7c). Compact mode now
        # keeps the bar from reaching that fallback at usable window sizes.
        _sv_btn = self.toolbar.widgetForAction(self.act_show_values)
        if _sv_btn is not None:
            _sv_btn.setMinimumWidth(118)

        # Tag the five icon-only transport buttons so the global sheet can give
        # them FLAT rest chrome (transparent bg + border) — no outlined-pill box
        # around the 16px glyphs. The text toggles (Show values / HUD) keep the
        # base outlined QToolButton look; only these five are re-scoped (§S1.10a-2).
        for _act in (
            self.act_to_start,
            self.act_step_back,
            self.act_play,
            self.act_step_fwd,
            self.act_to_end,
        ):
            _tbtn = self.toolbar.widgetForAction(_act)
            if _tbtn is not None:
                _tbtn.setObjectName("transportButton")

        self.act_to_start.triggered.connect(lambda: self._seek_from_shortcut(0))
        self.act_step_back.triggered.connect(self._on_step_back)
        self.act_play.toggled.connect(self._on_play_toggled)
        self.act_step_fwd.triggered.connect(self._on_step_forward)
        self.act_to_end.triggered.connect(lambda: self._seek_from_shortcut(len(self._steps)))
        self.act_show_values.toggled.connect(self.set_show_values)
        self.act_hud.toggled.connect(self._on_hud_toggled)

        root.addWidget(self.toolbar)

        # ---- Row 2: dataset row (Wave 3 §3) ----
        self.data_row = QWidget()
        data_layout = QHBoxLayout(self.data_row)
        data_layout.setContentsMargins(8, 8, 8, 8)
        data_layout.setSpacing(8)
        self.le_input = QLineEdit()
        self.le_input.setPlaceholderText("Array (comma ints) or choose a preset — e.g. 5,2,9,1,5,6")
        self.le_input.setToolTip("Enter comma-separated integers")
        self.cmb_preset = QComboBox()
        self.cmb_preset.setToolTip("Select a dataset preset")
        for preset in get_presets():
            self.cmb_preset.addItem(preset.label, preset.key)
            idx = self.cmb_preset.count() - 1
            self.cmb_preset.setItemData(idx, preset.description, Qt.ItemDataRole.ToolTipRole)
        self.cmb_preset.setFixedWidth(180)
        self.cmb_preset.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.le_seed = QLineEdit()
        self.le_seed.setPlaceholderText("seed (auto)")
        self.le_seed.setFixedWidth(100)
        self.le_seed.setToolTip("Random seed for reproducibility")
        self.btn_random = QPushButton("Generate")
        self.btn_random.setToolTip("Generate random dataset")
        self.btn_random.setObjectName("primary")
        # Benchmark relocated out of the toolbar to sit beside Export ▾, right of
        # Generate; neutral styling (Generate stays the sole primary) — §S1.8a-2.
        self.btn_benchmark = QPushButton("Benchmark")
        self.btn_benchmark.setToolTip("Run a performance benchmark")
        data_layout.addWidget(self.le_input, 1)
        data_layout.addWidget(self.cmb_preset)
        data_layout.addWidget(self.le_seed)
        data_layout.addWidget(self.btn_random)
        data_layout.addWidget(self.tbtn_export)
        data_layout.addWidget(self.btn_benchmark)
        root.addWidget(self.data_row)

        # ---- Scrub row (Step x/y + slider) ----
        self.scrub_container = QWidget()
        scrub_row = QHBoxLayout(self.scrub_container)
        self.lbl_scrub = QLabel("Step: 0/0")
        self.lbl_scrub.setObjectName("caption")
        self.sld_scrub = QSlider(Qt.Orientation.Horizontal)
        self.sld_scrub.setRange(0, 0)
        scrub_row.addWidget(self.lbl_scrub)
        scrub_row.addWidget(self.sld_scrub, 1)
        scrub_row.setSpacing(8)
        scrub_row.setContentsMargins(8, 0, 8, 4)
        root.addWidget(self.scrub_container)

        # ---- Narration callout card (Wave 3 §5) ----
        self.narration_card = QFrame()
        self.narration_card.setObjectName("narrationCard")
        narration_layout = QHBoxLayout(self.narration_card)
        narration_layout.setContentsMargins(10, 6, 10, 6)
        narration_layout.setSpacing(8)
        self.narration_icon = QLabel("ℹ")
        self.narration_icon.setObjectName("narrationIcon")
        self.narration_icon.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.lbl_narration = QLabel()
        self.lbl_narration.setObjectName("narrationLabel")
        self.lbl_narration.setWordWrap(True)
        self.lbl_narration.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_narration.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.lbl_narration.setMaximumHeight(self.fontMetrics().height() * 2 + 12)
        narration_layout.addWidget(self.narration_icon, 0)
        narration_layout.addWidget(self.lbl_narration, 1)
        # Its place is kept while it is hidden, so that the canvas never changes size.
        policy = self.narration_card.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.narration_card.setSizePolicy(policy)
        self.lbl_narration.setFixedHeight(self.fontMetrics().height() * 2 + 12)
        self.narration_card.setVisible(False)
        root.addWidget(self.narration_card)

        # ---- Stat chips (Wave 3 §4) ----
        self.stat_chips = QFrame()
        self.stat_chips.setObjectName("statChips")
        chips_layout = QHBoxLayout(self.stat_chips)
        chips_layout.setContentsMargins(0, 0, 0, 0)
        chips_layout.setSpacing(8)
        self.chip_comparisons = QLabel()
        self.chip_comparisons.setObjectName("chipComparisons")
        self.chip_swaps = QLabel()
        self.chip_swaps.setObjectName("chipSwaps")
        self.chip_writes = QLabel()
        self.chip_writes.setObjectName("chipWrites")
        self.chip_steps = QLabel()
        self.chip_steps.setObjectName("chipSteps")
        self.chip_cpu = QLabel()
        self.chip_cpu.setObjectName("chipCpu")
        self._stat_chip_specs = [
            (self.chip_comparisons, "Comparisons"),
            (self.chip_swaps, "Swaps"),
            (self.chip_writes, "Writes"),
            (self.chip_steps, "Steps"),
            (self.chip_cpu, "Execution Time"),
        ]
        for chip, _caption in self._stat_chip_specs:
            chips_layout.addWidget(chip)
        chips_layout.addStretch(1)
        root.addWidget(self.stat_chips)

        # ---- Canvas card + inspector splitter (Wave 3 §5) ----
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.canvas_card = QFrame()
        self.canvas_card.setObjectName("canvasCard")
        # compareMode is a static per-instance fact (show_controls is fixed at
        # construction); the global sheet reads it to make the card inert in
        # compare (avoids the triple-rectangle around a focused pane).
        self.canvas_card.setProperty("compareMode", not self._show_controls)
        canvas_layout = QVBoxLayout(self.canvas_card)
        canvas_layout.setContentsMargins(12, 12, 12, 12)
        canvas_layout.setSpacing(8)
        self.canvas = VisualizationCanvas(
            self._get_canvas_state,
            self.cfg,
            min_height=220 if self._show_controls else 160,
        )
        self.canvas.set_show_labels(self._show_values)
        canvas_layout.addWidget(self.canvas, 1)

        self.legend_row = QWidget()
        self.legend_row.setObjectName("legendRow")
        legend_layout = QHBoxLayout(self.legend_row)
        legend_layout.setContentsMargins(0, 0, 0, 0)
        legend_layout.setSpacing(12)
        self._legend_chips: list[tuple[QLabel, str, str]] = []
        for caption, token in self.LEGEND_OPS:
            chip = QLabel()
            chip.setObjectName("legendChip")
            legend_layout.addWidget(chip)
            self._legend_chips.append((chip, caption, token))
        legend_layout.addStretch(1)
        canvas_layout.addWidget(self.legend_row)
        splitter.addWidget(self.canvas_card)

        self.inspector = QTabWidget()
        self.inspector.setObjectName("inspector")
        # Compare reparents this into a narrow detail area where the tab titles
        # truncated to "Deta…/Ste…/L…" (user report): keep full titles and let
        # the tab bar scroll instead of eliding.
        tab_bar = self.inspector.tabBar()
        if tab_bar is not None:
            tab_bar.setElideMode(Qt.TextElideMode.ElideNone)
            tab_bar.setUsesScrollButtons(True)
        self.right_panel = self.inspector
        self.metadata_view = QTextBrowser()
        self.metadata_view.setObjectName("metadataView")
        self.metadata_view.setOpenExternalLinks(True)
        self.metadata_view.setReadOnly(True)
        self.metadata_view.setMinimumHeight(180)
        self.metadata_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        # (metadata_view background is set once, theme-tracked, in apply_theme —
        # the sole justified per-widget sheet; the _build_ui duplicate was dead.)
        self.lst_steps = QListWidget()
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.inspector.addTab(self.metadata_view, "Details")
        self.inspector.addTab(self.lst_steps, "Steps")
        self.inspector.addTab(self.txt_log, "Log")
        splitter.addWidget(self.inspector)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([1_000_000, 660_000])

        # ---- Legacy transport controls: kept (hidden) so the existing state
        # machine / slots / tests keep working; the visible controls now live
        # in the toolbar (Wave 3 §3). ----
        self._legacy_controls = QWidget()
        legacy_layout = QVBoxLayout(self._legacy_controls)
        legacy_layout.setContentsMargins(0, 0, 0, 0)
        self.btn_start = QPushButton("Start")
        self.btn_start.setObjectName("primary")
        self.btn_pause = QPushButton("Pause")
        self.btn_reset = QPushButton("Reset")
        self.btn_export = QPushButton("Export")
        # btn_benchmark is created up in the data row (§S1.8a-2); the remaining
        # legacy buttons stay hidden here to feed the existing state machine.
        self.btn_step_fwd = QPushButton("▶")
        self.btn_step_back = QPushButton("◀")
        self.chk_labels = QCheckBox("Show values")
        for _w in (
            self.btn_start,
            self.btn_pause,
            self.btn_reset,
            self.btn_export,
            self.btn_step_fwd,
            self.btn_step_back,
            self.chk_labels,
        ):
            legacy_layout.addWidget(_w)
        self._legacy_controls.setVisible(False)
        root.addWidget(self._legacy_controls)

        root.addWidget(splitter, 1)

        mono_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        if mono_font.pointSize() > 0:
            mono_font.setPointSize(max(9, mono_font.pointSize() - 1))
        self.lst_steps.setFont(mono_font)
        self.txt_log.setFont(mono_font)
        # (font-size 11px already comes from the global QListWidget rule.)
        self.lst_steps.itemActivated.connect(self._on_step_item_activated)

        focusables = [
            self.le_input,
            self.cmb_preset,
            self.le_seed,
            self.spn_fps,
            self.sld_fps,
            self.sld_scrub,
            self.btn_random,
            self.lst_steps,
            self.txt_log,
        ]
        is_macos = sys.platform == "darwin"
        for w in focusables:
            w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            if is_macos:
                w.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)

        self._render_metadata()

        QWidget.setTabOrder(self.le_input, self.cmb_preset)
        QWidget.setTabOrder(self.cmb_preset, self.le_seed)
        QWidget.setTabOrder(self.le_seed, self.btn_random)
        QWidget.setTabOrder(self.btn_random, self.sld_scrub)

        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        # Compare Mode supplies its own controls and uses the HUD for counts.
        self.toolbar.setVisible(self._show_controls)
        self.data_row.setVisible(self._show_controls)
        self.scrub_container.setVisible(self._show_controls)
        # Execution time stays visible even when Details hides the comparison HUD.
        if not self._show_controls:
            for chip, _ in self._stat_chip_specs:
                chip.setVisible(chip is self.chip_cpu)
        # Compare panes carry the HUD instead; the legend chips row rendered as
        # cramped boxed cells inside compare's pane chrome (user report) —
        # single-mode chrome until Wave 4 restyles compare properly.
        self.legend_row.setVisible(self._show_controls)

        if self._show_controls:
            hud_raw = self._settings.value("single/hud_visible", 0)
            try:
                hud_on = bool(int(hud_raw))
            except (TypeError, ValueError):
                hud_on = False
            self._hud_visible = hud_on
            self.act_hud.blockSignals(True)
            self.act_hud.setChecked(hud_on)
            self.act_hud.blockSignals(False)

        # The app-wide stylesheet is owned by the host window (apply_app_theme);
        # here we only sync canvas/card/chip/legend colors to the stored theme.
        self.apply_theme(self._theme)

    # ---------- Wave 3: algorithm swap (§2) ----------

    def set_algorithm(self, key: str, keep_dataset: bool = True) -> None:
        """Swap the visualized algorithm in place (Wave 3 §2).

        With ``keep_dataset=True`` the same input starts a new run of the new
        algorithm (apples-to-apples teaching). With ``keep_dataset=False`` a new
        dataset is generated from the current preset and seed.
        """
        if key not in REGISTRY or key not in INFO:
            raise KeyError(f"Unknown algorithm: {key!r}")
        self.algo_info = INFO[key]
        self.algo_func = REGISTRY[key]
        self.title = self.algo_info.name
        if keep_dataset:
            self._load(self._run.dataset)
        else:
            self._on_randomize()
        self._render_metadata()

    # ---------- responsive toolbar ----------

    def resizeEvent(self, event: QResizeEvent | None) -> None:
        super().resizeEvent(event)
        self._apply_toolbar_density()

    def _apply_toolbar_density(self) -> None:
        """Shed toolbar CHROME before Qt evicts a CONTROL into the overflow popup.

        The bar's fixed content (5 transport buttons, the FPS group, Show values,
        HUD) plus 16px inter-item spacing and two 33px separators needs ~909px.
        At the 980px window floor the bar only gets ~699px, so Qt's extension
        swallowed Show values and HUD -- the toggles vanished behind a chevron
        exactly when the window was too small to go hunting for them.

        Compact mode reclaims the ~226px that was pure whitespace: the
        separators go first, then the FPS slider (its spinbox still shows and
        edits the value, so no capability is lost). Controls always stay on the
        bar. Restoring uses a wider threshold than collapsing so a drag that
        lands on the boundary cannot strobe the layout.
        """
        toolbar = getattr(self, "toolbar", None)
        if toolbar is None:
            return
        width = toolbar.width()
        if width <= 0:
            return

        compact = self._toolbar_compact
        if not compact and width < _TOOLBAR_COMPACT_W:
            compact = True
        elif compact and width > _TOOLBAR_COMPACT_W + _TOOLBAR_COMPACT_HYSTERESIS:
            compact = False
        if compact == self._toolbar_compact:
            return
        self._toolbar_compact = compact

        for separator in self._toolbar_separators:
            separator.setVisible(not compact)
        slider = getattr(self, "sld_fps", None)
        if slider is not None:
            slider.setVisible(not compact)
        layout = toolbar.layout()
        if layout is not None:
            layout.setSpacing(6 if compact else 16)

    # ---------- Wave 3: toolbar / chips / cards ----------

    def _theme_tokens(self) -> Theme:
        """Resolve the active Theme token bundle from the stored legacy literal."""
        return theme_for_settings(self._theme)

    def _repaint_transport_icons(self) -> None:
        """(Re)generate the five transport glyphs in the active ``theme.text``
        (§S1.10a). Called at construction and on every ``apply_theme`` so the
        glyphs adapt on a theme toggle (platform standardIcon pixmaps do not).
        The play action reflects the live play/pause state via the regenerated
        ``self._icon_play`` / ``self._icon_pause``."""
        color = self._theme_tokens().text
        self._icon_play = _icon_play(color)
        self._icon_pause = _icon_pause(color)
        self.act_to_start.setIcon(_icon_skip_back(color))
        self.act_step_back.setIcon(_icon_seek_back(color))
        self.act_step_fwd.setIcon(_icon_seek_fwd(color))
        self.act_to_end.setIcon(_icon_skip_fwd(color))
        self.act_play.setIcon(self._icon_pause if self.act_play.isChecked() else self._icon_play)

    def _on_play_toggled(self, checked: bool) -> None:
        if checked != self.pane.is_running:
            self._on_pause() if self._run.started else self._on_start()
        # Play is a no-op without a usable array: show the real state again.
        self._sync_controls()

    def _on_hud_toggled(self, checked: bool) -> None:
        self.set_show_hud(checked)
        self._remember("single/hud_visible", int(bool(checked)))

    def _on_export_format(self, suffix: str) -> None:
        """Export a single format chosen from the toolbar Export ▾ menu."""
        self._export((suffix,), f"steps{suffix}")

    def _export(self, suffixes: tuple[str, ...], suggestion: str) -> None:
        # What is saved is what was on screen when Export was chosen. The dialog can
        # stay open while a typed array replaces the run.
        run = self._run.replay()
        picture = self.canvas.grab()
        if suffixes != (".png",) and not run.steps:
            self._warn("No steps to export yet.")
            return
        chosen, selected = QFileDialog.getSaveFileName(
            self,
            "Export",
            suggestion,
            ";;".join(_EXPORT_FORMATS[s] for s in suffixes),
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        if not chosen:
            return
        try:
            suffix = suffixes[0]
            if len(suffixes) > 1:
                typed = Path(chosen).suffix.lower()
                suffix = typed or next(
                    (s for s, name in _EXPORT_FORMATS.items() if name == selected), ".csv"
                )
                if suffix not in suffixes:
                    raise ValueError(f"Unsupported export format: {suffix}")
            path = with_ending(self, chosen, suffix)
            if path is None:
                return
            if suffix == ".csv":
                self._export_csv(str(path), run)
                summary = f"CSV ({len(run.steps)} rows)"
            elif suffix == ".json":
                self._export_json(str(path), run)
                summary = "JSON trace"
            elif suffix == ".png":
                self._export_png(str(path), picture)
                summary = "PNG snapshot"
            else:
                self._export_gif(str(path), run)
                summary = "GIF animation"
            self.txt_log.append(f"Exported {summary} to {path}")
        except Exception as exc:
            self._error(str(exc))

    def _render_chips(self) -> None:
        """Refresh the stat chips from the SAME state dict as the canvas HUD."""
        if getattr(self, "chip_comparisons", None) is None:
            return
        theme = self._theme_tokens()
        metrics = self._get_canvas_state()["metrics"]
        total = metrics.get("total_steps", 0)
        values = {
            "Comparisons": str(metrics.get("comparisons", 0)),
            "Swaps": str(metrics.get("swaps", 0)),
            "Writes": str(metrics.get("writes", 0)),
            "Steps": f"{metrics.get('step_idx', 0)}/{total}",
            "Execution Time": metrics["cpu_display"],
        }
        self.chip_cpu.setToolTip(metrics["cpu_error"] or (
            "Median CPU time across seven runs, including step generation and excluding animation."
        ))
        for chip, caption in self._stat_chip_specs:
            chip.setText(
                f'<span style="color:{theme.text_secondary};font-size:11px;">{caption}</span>'
                f'&nbsp;<span style="color:{theme.text};font-family:monospace;">'
                f"{values[caption]}</span>"
            )

    def _render_legend_chips(self) -> None:
        if not getattr(self, "_legend_chips", None):
            return
        theme = self._theme_tokens()
        for chip, caption, token in self._legend_chips:
            color = getattr(theme, token)
            chip.setText(
                f'<span style="color:{color};">■</span> '
                f'<span style="color:{theme.text_secondary};">{caption}</span>'
            )

    def _refresh_themed_content(self) -> None:
        """Re-render the token-colored rich text of the chips + legend swatches.

        Wave 4 migrated the chrome QSS (#statChips, #canvasCard, #narrationCard,
        legend/sidebar) into the single app sheet (professional_theme). What
        REMAINS per-widget here is content, not style: the stat chips and legend
        swatches embed the active theme's hex in their rich text, so they must be
        re-rendered on every apply_theme() or the no-stale-theme rich-text sweep
        would flag the previous theme's colors.
        """
        if getattr(self, "stat_chips", None) is None:
            return
        self._render_legend_chips()
        self._render_chips()

    def _render_metadata(self) -> None:
        if self.metadata_view is None:
            return

        info = self.algo_info
        traits = [
            "Stable" if info.stable else "Unstable",
            "In-place" if info.in_place else "Out-of-place",
            "Comparison sort" if info.comparison else "Non-comparison",
        ]
        trait_html = " · ".join(escape(t) for t in traits)

        desc_html = (
            f"<p style='margin:4px 0 8px 0;'>{escape(info.description)}</p>"
            if info.description
            else ""
        )

        notes_html = ""
        if info.notes:
            notes_items = "".join(
                f"<li style='margin:2px 0;'>{escape(note)}</li>" for note in info.notes
            )
            notes_html = (
                "<p style='margin:8px 0 4px 0;'><strong>Highlights</strong></p>"
                f"<ul style='margin:0 0 8px 0; padding-left:20px;'>{notes_items}</ul>"
            )

        complexity_rows = []
        for label, key in (("Best", "best"), ("Average", "avg"), ("Worst", "worst")):
            value = info.complexity.get(key)
            if value:
                complexity_rows.append(
                    f"<tr><th style='text-align:left;padding:2px 12px 2px 0;font-weight:500;'>{label}:</th>"
                    f"<td style='padding:2px 0;'>{escape(value)}</td></tr>"
                )
        complexity_html = ""
        if complexity_rows:
            complexity_html = (
                "<p style='margin:8px 0 4px 0;'><strong>Complexity</strong></p>"
                "<table style='border-collapse:collapse;font-size:11px;margin:0 0 8px 0;'>"
                + "".join(complexity_rows)
                + "</table>"
            )

        accent = self._theme_style.get("legend_fg", self._theme_tokens().text_secondary)
        html = f"""
<div style="font-size:12px; line-height:1.5; padding:4px;">
  <p style="font-weight:600; margin:0 0 4px 0; font-size:14px;">{escape(info.name)}</p>
  <p style="margin:0 0 6px 0; color:{accent}; font-size:11px;">{trait_html}</p>
  {desc_html}
  {notes_html}
  {complexity_html}
</div>
"""
        self.metadata_view.setHtml(html)

    # ---------- public adapters (Pane API) ----------

    def set_show_hud(self, show: bool) -> None:
        self._hud_visible = bool(show)
        self.canvas.update()

    def set_show_values(self, show: bool) -> None:
        self._show_values = bool(show)
        self.canvas.set_show_labels(self._show_values)
        for toggle in (self.chk_labels, self.act_show_values):
            with QSignalBlocker(toggle):
                toggle.setChecked(self._show_values)
        self._remember("viz/show_values", int(self._show_values))

    def show_values(self) -> bool:
        return self._show_values

    def total_steps(self) -> int:
        return self._run.total or 0

    def total_steps_known(self) -> bool:
        return self._run.total is not None

    # ---------- player bridge (public, no privates from callers) ----------

    def player_step_forward(self) -> bool:
        # Returning False makes the Player finish, and its callback is the single
        # owner of the finish display.
        try:
            moved = self._run.advance()
        except Exception as exc:  # an unexpected error inside a sort
            self._error(str(exc))
            return False
        if moved:
            self._refresh()
        return moved

    def player_step_back(self) -> bool:
        """Rewind one step if possible for external players."""
        if self._run.position == 0:
            return False
        self._seek(self._run.position - 1)
        return True

    def player_step_index(self) -> int:
        return self._run.position

    def player_reset(self) -> None:
        self._load(self._run.dataset)

    def set_fps(self, fps: int) -> None:
        """Set the playback speed. The player owns it, and the two controls show it."""
        fps = max(self.cfg.fps_min, min(self.cfg.fps_max, int(fps)))
        self.pane.set_visual_fps(fps)
        for widget in (self.sld_fps, self.spn_fps):
            with QSignalBlocker(widget):
                widget.setValue(fps)
        self._remember("viz/fps", fps)
        self.canvas.update()

    def prime_external_run(
        self, array: list[int], preset: str = CUSTOM, seed: int | None = None
    ) -> None:
        """Show ``array`` and record its steps now, so that the total is known."""
        if not array:
            raise ValueError("Array cannot be empty")
        self._load(Dataset(tuple(array), preset, seed))
        self._start_run(ahead=PRECOMPUTE_STEP_CAP)

    def apply_theme(self, theme: str) -> None:
        if theme not in THEME_PRESETS:
            theme = DEFAULT_THEME
        self._theme = theme
        # Repaint the transport glyphs in the new theme.text (§S1.10a). Guarded
        # because apply_theme resolves theme.text from self._theme, but the
        # toolbar (act_play et al.) is built later in __init__.
        if hasattr(self, "act_play"):
            self._repaint_transport_icons()
        preset = THEME_PRESETS[theme]
        for key, value in preset["cfg"].items():
            if key not in self.cfg.chosen:
                setattr(self.cfg, key, value)
        self._theme_style = preset["style"].copy()
        if self.right_panel is not None:
            palette = self.right_panel.palette()
            palette.setColor(self.right_panel.backgroundRole(), QColor(self.cfg.bg_color))
            self.right_panel.setPalette(palette)
        # metadata_view background (surface card + text) is now owned by the
        # global sheet (QTextBrowser#metadataView), Wave-4 single-owner migration.
        self._update_legend_text()
        self._apply_stylesheet()
        self._refresh_themed_content()
        self.canvas.update()
        self._render_metadata()

    def _update_legend_text(self) -> None:
        if self.legend_label is None:
            return
        self.legend_label.setText(
            "<b>Legend</b><br/>"
            f"<span style='color:{self.cfg.key_color};'>■</span> Key  "
            f"<span style='color:{self.cfg.shift_color};'>■</span> Shift  "
            f"<span style='color:{self.cfg.cmp_color};'>■</span> Compare  "
            f"<span style='color:{self.cfg.swap_color};'>■</span> Swap  "
            f"<span style='color:{self.cfg.pivot_color};'>■</span> Pivot"
        )

    def _apply_stylesheet(self) -> None:
        # No-op: styling is owned by the app-wide sheet (apply_app_theme).
        # Kept because apply_theme() calls it; the two former dead variants
        # (_apply_stylesheet_old / _apply_stylesheet_disabled) were removed.
        return

    def _rebind(self) -> None:
        self.btn_random.clicked.connect(self._on_randomize)
        self.btn_start.clicked.connect(self._on_start)
        self.btn_pause.clicked.connect(self._on_pause)
        self.btn_reset.clicked.connect(self._on_reset)
        self.sld_fps.valueChanged.connect(self.set_fps)
        self.spn_fps.valueChanged.connect(self.set_fps)
        self.btn_export.clicked.connect(self._on_export)
        self.btn_benchmark.clicked.connect(self._on_benchmark)
        # Arm the auto-apply debounce on genuine user edits only. textEdited
        # (unlike textChanged) does NOT fire on programmatic setText, so the
        # persisted-input restore in _restore_preferences no longer schedules a
        # 1.5s-later _set_array that would clobber a completed/in-progress run
        # (VR-1: zeroed Player._logical_accum + step_idx in the post-finish window).
        self.le_input.textEdited.connect(lambda: self._edit.note(0))
        self.le_input.editingFinished.connect(self._remember_input)
        self.sld_scrub.valueChanged.connect(self._on_scrub_move)
        self.btn_step_fwd.clicked.connect(self._on_step_forward)
        self.btn_step_back.clicked.connect(self._on_step_back)
        self.chk_labels.toggled.connect(self.set_show_values)

    # ---------- transport wrappers

    def _transport_play(self) -> None:
        if not self._ensure_run_is_ready():
            return
        self.pane.play()
        fps = self.pane.visual_fps
        self.txt_log.append(f"Started at {fps} FPS")
        LOGGER.info("Start algo=%s fps=%d n=%d", self.title, fps, len(self._run.dataset.values))

    def _transport_toggle_pause(self) -> None:
        if not self.pane.is_running and not self._ensure_run_is_ready():
            return
        self.pane.toggle_pause()
        self.txt_log.append("Resumed" if self.pane.is_running else "Paused")

    def _transport_reset(self) -> None:
        self._load(self._run.dataset)
        self.txt_log.append("Reset")

    def _transport_step_forward(self) -> None:
        # At the end of a finished run there is no next step, and Step does not start again.
        if self._ensure_run_is_ready(restart=False):
            self.pane.step_forward()

    def _transport_step_back(self) -> None:
        self.pane.step_back()

    def _install_shortcuts(self) -> None:
        # Only install shortcuts if we're showing controls (Single mode)
        # In Compare mode, shortcuts are handled by CompareWindow
        if not self._show_controls:
            return

        # The same handlers as the buttons, so a key explains bad input too.
        shortcuts = [
            ("S", self._on_start),
            ("Space", self._on_pause),
            ("R", self._on_randomize),
            ("Left", self._on_step_back),
            ("Right", self._on_step_forward),
        ]
        for seq, handler in shortcuts:
            shortcut = QShortcut(QKeySequence(seq), self)
            shortcut.activated.connect(handler)
            self._shortcuts.append(shortcut)

    def disable_shortcuts(self) -> None:
        """Disable all keyboard shortcuts (used in Compare mode)."""
        for shortcut in self._shortcuts:
            shortcut.setEnabled(False)

    def _restore_preferences(self) -> None:
        if not self._show_controls:
            # A Compare pane has no preferences of its own: its window owns them.
            self.set_fps(self.cfg.fps_default)
            return
        settings = self._settings
        self.set_fps(read_int(settings, "viz/fps", self.cfg.fps_default))
        self.set_show_values(bool(read_int(settings, "viz/show_values", 0)))

        preset = read_text(settings, "viz/preset", DEFAULT_PRESET_KEY)
        if self.cmb_preset.findData(preset) < 0:
            preset = DEFAULT_PRESET_KEY
        self.cmb_preset.setCurrentIndex(self.cmb_preset.findData(preset))

        seed_text = read_text(settings, "viz/seed")
        self._seed.restore(seed_text, bool(read_int(settings, "viz/seed_automatic", 0)))
        with suppress(ValueError):
            self._load(Dataset((), preset, parse_seed(seed_text)))

        # Text that is not an array stays a waiting edit, so Play explains it.
        self.le_input.setText(read_text(settings, "viz/last_input"))
        with suppress(ArrayTextError):
            values = parse_values(self.le_input.text(), self.cfg.max_n)
            if values:
                self._load(Dataset(values))
            self._edit.applied()

    def _remember(self, key: str, value: Any) -> None:
        """Save a preference of the Single Visualizer. Compare panes save none."""
        if self._show_controls:
            self._settings.setValue(key, value)

    def _remember_input(self) -> None:
        """Save what was typed. Text that is not an array leaves the last one saved."""
        with suppress(ArrayTextError):
            parse_values(self.le_input.text(), self.cfg.max_n)
            self._remember("viz/last_input", self.le_input.text())

    def _set_narration(self, text: str | None = None) -> None:
        if getattr(self, "lbl_narration", None) is None:
            return
        message = text.strip() if isinstance(text, str) else ""
        if not message and self._narration_default:
            message = self._narration_default
        self.lbl_narration.setText(message)
        card = getattr(self, "narration_card", None)
        if card is not None:
            card.setVisible(bool(message))
        else:
            self.lbl_narration.setVisible(bool(message))

    # ---------- UI state machine

    def _sync_controls(self, _running: bool | None = None) -> None:
        """Enable what the player and the run allow. Nothing else decides this."""
        running, run = self.pane.is_running, self._run
        idle, has_array, has_steps = not running, bool(run.dataset.values), bool(run.steps)

        for field in (self.le_input, self.cmb_preset, self.le_seed, self.btn_random):
            field.setEnabled(idle)
        self.btn_start.setEnabled(idle)
        self.btn_pause.setEnabled(running or run.started)
        self.btn_reset.setEnabled(idle and has_array)
        self.btn_export.setEnabled(idle and has_steps)
        self.btn_benchmark.setEnabled(idle)
        self.sld_scrub.setEnabled(idle and has_steps)
        # An array alone is enough to step: the first step starts its run.
        self.btn_step_fwd.setEnabled(idle and has_array)
        self.btn_step_back.setEnabled(idle and run.position > 0)

        with QSignalBlocker(self.act_play):
            self.act_play.setChecked(running)
        self.act_play.setIcon(self._icon_pause if running else self._icon_play)
        self.act_step_fwd.setEnabled(idle and has_array)
        self.act_step_back.setEnabled(idle and run.position > 0)
        self.act_to_start.setEnabled(idle and has_array)
        self.act_to_end.setEnabled(idle and has_steps)
        self.tbtn_export.setEnabled(idle and has_steps)

    # ---------- state and metrics

    def _get_canvas_state(self) -> dict[str, Any]:
        return self._canvas_state_of(self._run) | {"confirm": self._confirm_indices}

    def recent_steps(self, count: int) -> list[Step]:
        """The last ``count`` steps up to the position on screen."""
        run = self._run
        return run.steps[max(0, run.position - count) : run.position]

    def _canvas_state_of(self, run: Run) -> dict[str, Any]:
        view = run.view
        result = run.record.get("measurement") if run.record else None
        cpu = result.display() if result else ("Measuring…" if run.record else "Pending")
        return {
            "array": view.array,
            "highlights": view.highlights,
            "focus": view.focus,
            "metrics": {
                "algo": self.title,
                "comparisons": view.comparisons,
                "swaps": view.swaps,
                "writes": view.writes,
                "fps": self.pane.visual_fps,
                "step_idx": run.position,
                "total_steps": len(run.steps) if run.total is None else run.total,
                "finished": run.shows_result,
                "cpu_display": cpu,
                "cpu_error": result.error if result else "",
                "preset": run.dataset.preset,
                "seed": run.dataset.seed,
            },
            "hud_visible": self._hud_visible,
        }

    def _load(self, dataset: Dataset) -> None:
        """Show ``dataset`` as a new run. Every new array and algorithm comes through here."""
        self._stop_finish_animation()
        self.pane.reset()
        self._run = Run(dataset, self.title, stride=self.cfg.checkpoint_stride)
        self.lst_steps.clear()
        self._listed_steps = 0
        self._refresh()

    def _start_run(self, ahead: int = 0) -> None:
        self._run.start(self._next_run_number, self._generate_steps, ahead)
        self._next_run_number += 1
        self._refresh()

    def _refresh(self) -> None:
        """Make every widget show the current run at its current position."""
        run = self._run
        if run.shows_result:
            self._confirm_indices = tuple(range(len(run.view.array))) if run.is_sorted else ()
            self._set_narration(
                "Array sorted!" if run.is_sorted else "Finished with a wrong result."
            )
        else:
            self._confirm_indices = ()
            self._set_narration(run.view.narration)
        self._sync_step_list()
        self._update_scrub_ui()
        self._render_chips()
        self._sync_controls()
        self.canvas.update()

    def _set_array(self, arr: list[int], *, persist: bool = True) -> None:
        if not arr:
            raise ValueError("Array cannot be empty")
        if persist:
            self._load(Dataset(tuple(arr)))
            self._remember("viz/last_input", format_values(arr))
        else:
            self._load(replace(self._run.dataset, values=tuple(arr)))

    # ---------- controls

    def _on_randomize(self) -> None:
        try:
            n = self.cfg.default_n
            preset_key = self.cmb_preset.currentData(Qt.ItemDataRole.UserRole)
            if not isinstance(preset_key, str):
                preset_key = DEFAULT_PRESET_KEY

            seed = self._seed.take()
            arr = generate_dataset(
                preset_key,
                n,
                self.cfg.min_val,
                self.cfg.max_val,
                random.Random(seed),
            )
            self._load(Dataset(tuple(arr), preset_key, seed))
            self.le_input.clear()
            self._edit.applied()
            self._remember("viz/last_input", "")
            self._remember("viz/preset", preset_key)
            self._remember("viz/seed", seed)
            self._remember("viz/seed_automatic", int(self._seed.automatic))
            self.txt_log.append(f"Generated preset={preset_key} seed={seed} n={n}")
            LOGGER.info("Generated preset=%s seed=%d n=%d", preset_key, seed, n)
        except Exception as e:
            self._error(str(e))

    def _settle_edit(self) -> None:
        """Use a waiting edit now. Raises ``ArrayTextError`` if the text is not an array."""
        if not self._show_controls or not self._edit.waiting:
            return
        values = parse_values(self.le_input.text(), self.cfg.max_n)
        if values and values != self._run.dataset.values:
            self._set_array(list(values))
        self._edit.applied()

    def _on_typing_paused(self) -> None:
        # Text that is not an array yet stays in the field. Play and Step explain it.
        if not self.pane.is_running:
            with suppress(ArrayTextError):
                self._settle_edit()

    def _ensure_run_is_ready(self, *, restart: bool = True) -> bool:
        """Use a waiting edit, then have a started run: the one on screen, or a new one.

        A run that shows its result starts again, unless ``restart`` is false.
        """
        self._settle_edit()
        if self._run.started and not (restart and self._run.shows_result and self._show_controls):
            return True  # a finished Compare pane stays finished while the other goes on
        if not self._run.dataset.values:
            self._on_randomize()
            if not self._run.dataset.values:
                return False
        elif self._run.started:
            self._load(self._run.dataset)
        self._start_run()
        return True

    def _on_start(self) -> None:
        try:
            self._transport_play()
        except Exception as e:
            self._error(str(e))

    def _on_pause(self) -> None:
        try:
            self._transport_toggle_pause()
        except Exception as e:
            self._error(str(e))

    def _on_reset(self) -> None:
        try:
            self._transport_reset()
        except Exception as e:
            self._error(str(e))

    def _on_export(self) -> None:
        self._export(tuple(_EXPORT_FORMATS), "steps")

    def _on_benchmark(self) -> None:
        try:
            rows = self._collect_benchmark_rows()
            if not rows:
                self._warn("Finish the sort and wait for the CPU measurement before exporting.")
                return

            options = QFileDialog.Option.DontUseNativeDialog
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                "Save Benchmark Results",
                "benchmark.csv",
                "CSV (*.csv)",
                options=options,
            )
            path = with_ending(self, chosen, ".csv") if chosen else None
            if path is None:
                return

            with open(path, "w", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(self.BENCHMARK_COLUMNS)
                writer.writerows(rows)

            self.txt_log.append(f"Benchmark wrote {len(rows)} rows to {path}")
        except Exception as exc:
            self._error(str(exc))

    def _export_csv(self, path: str, run: Run | None = None) -> None:
        write_csv(run or self._run, path)

    def _export_json(self, path: str, run: Run | None = None) -> None:
        write_json(
            run or self._run,
            path,
            {"min": self.cfg.min_val, "max": self.cfg.max_val, "fps": self.pane.visual_fps},
        )

    def _export_png(self, path: str, picture: QPixmap | None = None) -> None:
        if not (picture or self.canvas.grab()).save(path, "PNG"):
            raise OSError(f"Could not write {path}")

    def _export_gif(self, path: str, run: Run | None = None) -> None:
        # Drawn on a canvas of its own, so the window and its run stay as they are.
        run = run or self._run.replay()
        if not run.steps:
            raise ValueError("Run the algorithm before exporting a GIF.")
        canvas = VisualizationCanvas(lambda: self._canvas_state_of(run), self.cfg)
        canvas.set_show_labels(self._show_values)
        canvas.resize(self.canvas.size())
        frames: list[Image.Image] = []
        for position in gif_positions(run):
            run.seek(position)
            frames.append(fromqimage(canvas.grab().toImage()).convert("RGBA"))
        canvas.deleteLater()
        write_gif(frames, path, self.pane.visual_fps)

    def _collect_benchmark_rows(self) -> list[list[Any]]:
        row = self.get_last_run_benchmark_row()
        return [row] if row else []

    def get_last_run_benchmark_row(self, context: str = "") -> list[Any] | None:
        snapshot = self._benchmark_last_snapshot
        if not snapshot:
            return None

        result = snapshot.get("measurement")
        if result is None:
            return None
        dataset = snapshot["dataset"]
        cpu_ms = "" if result.median_ns is None else f"{result.median_ns / 1_000_000:.6f}"
        logical_ms = snapshot.get("logical_seconds", 0.0) * 1000
        wall_ms = snapshot.get("wall_seconds", 0.0) * 1000

        seed_value = snapshot.get("seed")
        row: list[Any] = [
            self.title,
            context,
            snapshot.get("run", 0),
            snapshot.get("preset", "custom"),
            "" if seed_value is None else seed_value,
            len(dataset),
            snapshot["steps"],
            snapshot.get("comparisons", 0),
            snapshot.get("swaps", 0),
            snapshot.get("writes", 0),
            cpu_ms,
            f"{logical_ms:.3f}",
            f"{wall_ms:.3f}",
            int(result.median_ns is not None),
            result.error,
            int(snapshot["sorted"]),
            result.trials,
        ]
        return row

    @pyqtSlot(int, object)
    def _receive_measurement(self, run: int, result: Measurement) -> None:
        record = self._run.record
        if record is None or record["run"] != run:
            return  # Reset, replacement input, or a newer run owns the display.
        record["measurement"] = result
        self._render_chips()

    # ---------- animation tick

    def _process_step(self, step: Step) -> None:
        self._run.append(step)
        self._refresh()

    def _record_benchmark_snapshot(self) -> None:
        run = self._run
        if run.record is not None or not run.dataset.values:
            return  # going back and reaching the end again does not make it another run
        run.record = {
            "dataset": list(run.dataset.values),
            "run": run.number,
            "preset": run.dataset.preset,
            "seed": run.dataset.seed,
            "steps": len(run.steps),
            "comparisons": run.view.comparisons,
            "swaps": run.view.swaps,
            "writes": run.view.writes,
            "logical_seconds": self.pane.logical_seconds(),
            "wall_seconds": self.pane.elapsed_seconds(),
            "sorted": run.is_sorted,
            "measurement": None,
        }
        submit(run.record, self.algo_func, self._receive_measurement)

    def _start_finish_animation(self) -> None:
        run, view = self._run, self._run.view
        self.txt_log.append(
            f"Finished. Comparisons={view.comparisons}, Swaps={view.swaps}, Writes={view.writes}"
        )
        LOGGER.info(
            "Finished algo=%s comps=%d swaps=%d writes=%d",
            self.title,
            view.comparisons,
            view.swaps,
            view.writes,
        )
        run.finish()
        self._record_benchmark_snapshot()
        self._stop_finish_animation()
        self._refresh()
        if not run.is_sorted:
            return

        # Confirm the bars one by one, then show the result again. The timer is kept
        # so that a new run can stop it (Wave-3 review finding #4).
        self._confirm_progress = 0
        self._confirm_indices = ()
        self._set_narration("Sort complete. Finalizing display…")
        self._finish_timer = QTimer(self)
        self._finish_timer.timeout.connect(self._finish_tick)
        self._finish_timer.start(int(1000 / 60))

    def _stop_finish_animation(self) -> None:
        self._confirm_progress = -1
        if self._finish_timer is not None:
            self._finish_timer.stop()
            self._finish_timer.deleteLater()
            self._finish_timer = None

    def _finish_tick(self) -> None:
        if self._confirm_progress < len(self._run.view.array):
            self._confirm_progress += 1
            self._confirm_indices = tuple(range(self._confirm_progress))
            self.canvas.update()
        else:
            self._stop_finish_animation()
            self._refresh()

    def _append_step_list(self, number: int, step: Step) -> None:
        important_ops = {"swap", "set", "shift", "pivot", "merge_mark", "key"}
        if number > 1 and number % self.STEP_LIST_SAMPLE_RATE and step.op not in important_ops:
            return
        text = f"{number:04d} | {step.op}: {step.indices}" + (
            f" -> {step.payload}" if step.payload is not None else ""
        )
        item = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, number)
        self.lst_steps.addItem(item)
        if self.lst_steps.count() > self.STEP_LIST_MAX_ITEMS:
            self.lst_steps.takeItem(0)

    def _sync_step_list(self) -> None:
        """List the steps recorded so far. Moving within the run changes only the selection."""
        steps = self._run.steps
        while self._listed_steps < len(steps):
            self._listed_steps += 1
            self._append_step_list(self._listed_steps, steps[self._listed_steps - 1])
        if self.lst_steps.isVisible():
            self._select_shown_step()

    def _select_shown_step(self) -> None:
        """Select the last listed step up to the position on screen."""
        low, high = 0, self.lst_steps.count()
        while low < high:
            middle = (low + high) // 2
            if self.lst_steps.item(middle).data(Qt.ItemDataRole.UserRole) <= self._run.position:
                low = middle + 1
            else:
                high = middle
        self.lst_steps.setCurrentRow(low - 1)

    def _apply_step(self, step: Step) -> None:
        self._run.view.apply(step)

    # ---------- scrub mode

    def _update_scrub_ui(self) -> None:
        # A precomputed run has a stable denominator even while its history grows.
        run = self._run
        total = run.total or len(run.steps)
        with QSignalBlocker(self.sld_scrub):
            self.sld_scrub.setRange(0, total)
            self.sld_scrub.setValue(run.position)
        self.lbl_scrub.setText(f"Step: {run.position}/{total}")

    def _on_scrub_move(self, val: int) -> None:
        self._seek_from_shortcut(val)

    def _seek_from_shortcut(self, target_idx: int) -> None:
        self.pane.pause()
        self._seek(target_idx)
        self.pane.sync_to_step(self._run.position)

    def _on_step_forward(self) -> None:
        try:
            self._transport_step_forward()
        except Exception as e:
            self._error(str(e))

    def _on_step_back(self) -> None:
        try:
            self._transport_step_back()
        except Exception as e:
            self._error(str(e))

    def _seek(self, target_idx: int) -> None:
        self._stop_finish_animation()
        self._run.seek(target_idx)
        self._refresh()

    def _on_step_item_activated(self, item: QListWidgetItem) -> None:
        if item is None:
            return
        step_idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(step_idx, int):
            self._seek_from_shortcut(step_idx)

    # ---------- utils

    def pause_if_running(self) -> None:
        if self.pane.is_running:
            self.pane.pause()
            self.txt_log.append("Paused (auto)")

    def hideEvent(self, event: QHideEvent | None) -> None:
        self.pause_if_running()
        super().hideEvent(event)

    def _warn(self, msg: str) -> None:
        self.txt_log.append(f"[WARN] {msg}")

    def _error(self, msg: str) -> None:
        self.txt_log.append(f"[ERROR] {msg}")
        LOGGER.exception(msg)
        QMessageBox.critical(self, self.title, msg)

    # ---------- step application and highlights

    def _narrate_step(self, step: Step) -> str:
        return self._run.view.describe(step)


class _VisualizerTransport:
    def __init__(self, visualizer: AlgorithmVisualizerBase) -> None:
        self._viz = visualizer

    def play(self) -> None:
        self._viz._transport_play()

    def toggle_pause(self) -> None:
        self._viz._transport_toggle_pause()

    def pause(self) -> None:
        if self._viz.pane.is_running:
            self._viz._transport_toggle_pause()

    def reset(self) -> None:
        self._viz._transport_reset()

    def step_forward(self) -> None:
        self._viz._transport_step_forward()

    def step_back(self) -> None:
        self._viz._transport_step_back()

    def capabilities(self) -> dict[str, bool]:
        return self._viz.pane.capabilities()

    def set_capability(self, key: str, value: bool) -> None:
        self._viz.pane.set_capability(key, value)

    def is_running(self) -> bool:
        return self._viz.pane.is_running
