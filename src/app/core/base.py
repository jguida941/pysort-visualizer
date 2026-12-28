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
import json
import logging
import os
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, fields
from html import escape
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, get_type_hints

from PIL import Image
from PIL.ImageQt import fromqimage
from PyQt6.QtCore import QPointF, QRect, QRectF, QSettings, QSize, Qt, QTimer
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
    QApplication,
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
from app.core.step import Step
from app.presets import DEFAULT_PRESET_KEY, generate_dataset, get_preset, get_presets
from app.ui_shared.design_system import MIDNIGHT, PAPER, Theme, theme_for_settings
from app.ui_shared.pane import Pane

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
                overrides[field.name] = cls._coerce(expected, raw)
        return cls(**overrides)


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
            gap = self._cfg.bar_gap_px
            bar_w = max(1, (w - 2 * self._cfg.padding_px - (n - 1) * gap) // max(1, n))
            x = self._cfg.padding_px

            max_val = max(arr)
            scale = (h - 2 * self._cfg.padding_px) / max(1, max_val)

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

            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            for i, v in enumerate(arr):
                bar_h = max(1, int(v * scale))
                y = h - self._cfg.padding_px - bar_h

                if i in confirm_idx:
                    brush = confb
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

                painter.drawRect(x, y, bar_w, bar_h)
                x += bar_w + gap

            labels_auto = (
                metrics.get("total_steps", 0) > 0
                and metrics.get("step_idx", 0) >= metrics.get("total_steps", 0)
                and n <= 40
            )
            if self._show_labels or labels_auto:
                painter.setPen(QColor(self._cfg.hud_color))
                font = painter.font()
                x = self._cfg.padding_px
                for v in arr:
                    bar_h = max(1, int(v * scale))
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
            logical_elapsed = metrics.get("elapsed_s", 0.0)
            wall_elapsed = metrics.get("wall_elapsed_s", logical_elapsed)
            hud_lines = [
                f"Algo: {metrics.get('algo','')}",
                preset_line,
                f"n={len(arr) if arr else 0} | FPS={metrics.get('fps', 0)}",
                (
                    f"Compare={metrics.get('comparisons', 0)} "
                    f"| Swaps={metrics.get('swaps', 0)} "
                    f"| Writes={metrics.get('writes', 0)}"
                ),
                (
                    f"Steps={metrics.get('step_idx', 0)}/{metrics.get('total_steps','?')} "
                    f"| Time={logical_elapsed:.2f}s"
                    + (f" (wall {wall_elapsed:.2f}s)" if wall_elapsed else "")
                ),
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
            painter.setBrush(QColor(0, 0, 0, 120))  # translucent black
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(bg_rect, 6, 6)

            # Text
            painter.setPen(QColor(self._cfg.hud_color))
            for i, line in enumerate(hud_lines):
                # drawText baseline is at y + ascent
                painter.drawText(x_text, y_text + fm.ascent() + i * line_h, line)

        painter.end()


# ------------------------ Base Visualizer ------------------------


class AlgorithmVisualizerBase(QWidget):
    """
    - Non-blocking animation using QTimer
    - Highlight persistence between ticks
    - Scrub mode via stored steps and periodic checkpoints
    - CSV export of step trace
    - Robust UI state machine
    """

    BENCHMARK_COLUMNS: list[str] = [
        "algo",
        "context",
        "run",
        "preset",
        "seed",
        "n",
        "steps",
        "comparisons",
        "swaps",
        "writes",
        "duration_cpu_ms",
        "duration_visual_ms",
        "duration_wall_ms",
        "sorted",
        "error",
    ]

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
        self._external_total_steps = 0
        self._precomputed_steps: list[Step] | None = None
        self._total_steps_known = False

        # Debounce timer for auto-applying typed input
        self._input_debounce_timer = QTimer(self)
        self._input_debounce_timer.setSingleShot(True)
        self._input_debounce_timer.setInterval(1500)  # 1.5 second delay after typing stops
        self._input_debounce_timer.timeout.connect(self._try_auto_apply_input)

        # Ensure this widget really paints a dark background (not the parent's light gray)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        pal = self.palette()
        pal.setColor(self.backgroundRole(), QColor(self.cfg.bg_color))
        self.setPalette(pal)

        # model
        self._array: list[int] = []
        self._initial_array: list[int] = []
        self._step_source: Iterator[Step] | None = None
        self._steps: list[Step] = []
        # checkpoint now stores: (step_idx, snapshot_array, comparisons, swaps, writes)
        self._checkpoints: list[tuple[int, list[int], int, int, int]] = []
        self._confirm_progress: int = -1

        # viz state
        self._highlights: dict[str, tuple[int, ...]] = {
            "compare": (),
            "swap": (),
            "pivot": (),
            "merge": (),
            "key": (),
            "shift": (),
        }
        self._confirm_indices: tuple[int, ...] = tuple()

        # metrics
        self._comparisons = 0
        self._swaps = 0
        self._writes = 0
        self._step_idx = 0
        self._narration_default = ""
        self._shortcuts: list[QShortcut] = []
        self._current_preset = DEFAULT_PRESET_KEY
        self._current_seed: int | None = None
        self._benchmark_next_run_id = 1
        self._benchmark_pending_run: dict[str, Any] | None = None
        self._benchmark_last_snapshot: dict[str, Any] | None = None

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
        # Refresh the stat chips AFTER the player has recorded logical time for
        # a step/seek — rendering only at the step-apply sites reads a clock
        # that is one step behind (Wave-3 review finding #3). No-op in compare
        # mode (chips are single-mode chrome).
        self.pane.logical_elapsed_updated.connect(self._on_logical_elapsed_for_chips)

        self._build_ui()
        self._rebind()
        self._install_shortcuts()
        self._restore_preferences()
        self._set_narration()
        self._update_ui_state("idle")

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
        self.act_to_start.setToolTip("Jump to start (Reset)")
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
        self.chip_time = QLabel()
        self.chip_time.setObjectName("chipTime")
        self._stat_chip_specs = [
            (self.chip_comparisons, "Comparisons"),
            (self.chip_swaps, "Swaps"),
            (self.chip_writes, "Writes"),
            (self.chip_steps, "Steps"),
            (self.chip_time, "Time"),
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

        # Toolbar / dataset / scrub / stat chips are single-mode chrome; hide
        # them when embedded controls-off (compare mode uses the HUD instead).
        self.toolbar.setVisible(self._show_controls)
        self.data_row.setVisible(self._show_controls)
        self.scrub_container.setVisible(self._show_controls)
        self.stat_chips.setVisible(self._show_controls)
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

        Reuses the existing prime/reset path (the same ``_set_array`` /
        ``_on_randomize`` used by Reset / Generate) so the widget lands in the
        exact state a fresh Reset would: step index, metrics, checkpoints,
        narration and canvas highlights all cleared. With ``keep_dataset=True``
        the SAME initial array is replayed (apples-to-apples teaching); with
        ``keep_dataset=False`` a new dataset is generated from the current
        preset + seed.
        """
        if key not in REGISTRY or key not in INFO:
            raise KeyError(f"Unknown algorithm: {key!r}")
        self.pane.pause()
        self._stop_finish_animation()  # a stale sweep must not outlive the switch
        self.algo_info = INFO[key]
        self.algo_func = REGISTRY[key]
        self.title = self.algo_info.name
        self._step_source = None
        self._confirm_progress = -1
        # The snapshot describes the PREVIOUS algorithm's run; keeping it would
        # let Benchmark export old visual metrics under the new algorithm's
        # name (Wave-3 review finding #2).
        self._benchmark_last_snapshot = None
        if keep_dataset:
            if self._initial_array:
                # Replay a COPY of the same initial array through the reset path.
                self._set_array(list(self._initial_array), persist=False)
        else:
            self._on_randomize()
        self._render_metadata()
        self._set_narration()
        self._render_chips()
        self._update_ui_state("idle")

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
        try:
            if checked and not self.pane.is_running:
                self._on_start()
            elif not checked and self.pane.is_running:
                self._transport_toggle_pause()
        finally:
            # Reflect the real playback state (play is a no-op with no data).
            running = self.pane.is_running
            if self.act_play.isChecked() != running:
                self.act_play.blockSignals(True)
                self.act_play.setChecked(running)
                self.act_play.blockSignals(False)
            self.act_play.setIcon(self._icon_pause if running else self._icon_play)

    def _on_hud_toggled(self, checked: bool) -> None:
        self.set_show_hud(checked)
        self._settings.setValue("single/hud_visible", int(bool(checked)))

    def _on_export_format(self, suffix: str) -> None:
        """Export a single format chosen from the toolbar Export ▾ menu."""
        if suffix != ".png" and not self._steps:
            self._warn("No steps to export yet.")
            return
        filters = {
            ".csv": "CSV (*.csv)",
            ".json": "JSON (*.json)",
            ".png": "PNG (*.png)",
            ".gif": "GIF (*.gif)",
        }
        options = QFileDialog.Option.DontUseNativeDialog
        path, _ = QFileDialog.getSaveFileName(
            self, "Export", f"steps{suffix}", filters[suffix], options=options
        )
        if not path:
            return
        try:
            if not path.lower().endswith(suffix):
                path = f"{path}{suffix}"
            if suffix == ".csv":
                self._export_csv(path)
                summary = f"CSV ({len(self._steps)} rows)"
            elif suffix == ".json":
                self._export_json(path)
                summary = "JSON trace"
            elif suffix == ".png":
                self._export_png(path)
                summary = "PNG snapshot"
            else:
                self._export_gif(path)
                summary = "GIF animation"
            self.txt_log.append(f"Exported {summary} to {path}")
        except Exception as exc:
            self._error(str(exc))

    def _on_logical_elapsed_for_chips(self, _seconds: float) -> None:
        self._render_chips()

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
            "Time": f"{metrics.get('elapsed_s', 0.0):.2f}s",
        }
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
        self.canvas.update()
        with suppress(AttributeError):
            self.chk_labels.blockSignals(True)
            self.chk_labels.setChecked(self._show_values)
            self.chk_labels.blockSignals(False)
        with suppress(AttributeError):
            self.act_show_values.blockSignals(True)
            self.act_show_values.setChecked(self._show_values)
            self.act_show_values.blockSignals(False)
        self._settings.setValue("viz/show_values", int(self._show_values))

    def show_values(self) -> bool:
        return self._show_values

    def total_steps(self) -> int:
        return self._external_total_steps if self._total_steps_known else 0

    def total_steps_known(self) -> bool:
        return self._total_steps_known

    # ---------- player bridge (public, no privates from callers) ----------

    def player_step_forward(self) -> bool:
        # If we have recorded steps and can advance within them
        if self._step_idx < len(self._steps):
            self._seek(self._step_idx + 1)
            return True

        # We're at or past the end of recorded steps
        # Try to generate the next step
        if self._step_source is not None:
            # On exhaustion _advance_step returns False and the Player's
            # _finish() callback starts the finish animation exactly once.
            return self._advance_step()

        # No more steps and no generator - we're already finished
        # Don't trigger finish animation again, just return false
        return False

    def player_step_back(self) -> bool:
        """Rewind one step if possible for external players."""
        if self._step_idx > 0:
            self._seek(self._step_idx - 1)
            return True
        return False

    def player_step_index(self) -> int:
        return self._step_idx

    def player_reset(self) -> None:
        self.pane.reset()
        if self._initial_array:
            self._set_array(self._initial_array, persist=False)
        self._step_source = None

    def set_fps(self, fps: int) -> None:
        fps_clamped = max(self.cfg.fps_min, min(self.cfg.fps_max, int(fps)))
        for widget in (self.sld_fps, self.spn_fps):
            widget.blockSignals(True)
            widget.setValue(fps_clamped)
            widget.blockSignals(False)
        self.pane.set_visual_fps(fps_clamped)
        self._settings.setValue("viz/fps", fps_clamped)

    def prime_external_run(self, array: list[int]) -> None:
        if not array:
            raise ValueError("Array cannot be empty")
        self.pane.pause()
        self._set_array(list(array), persist=False)
        step_trace: list[Step] = []
        exceeded_cap = False
        try:
            probe_generator = self._generate_steps(list(self._array))
            for idx, step in enumerate(probe_generator, start=1):
                if idx > PRECOMPUTE_STEP_CAP:
                    exceeded_cap = True
                    break
                step_trace.append(step)
        finally:
            # Ensure the probe generator is exhausted if we broke early.
            probe_generator = None

        if exceeded_cap:
            self._precomputed_steps = None
            self._external_total_steps = 0
            self._total_steps_known = False
            self._step_source = self._generate_steps(list(self._array))
        else:
            self._precomputed_steps = step_trace
            self._external_total_steps = len(step_trace)
            self._total_steps_known = True
            self._step_source = iter(step_trace)

        self._update_scrub_ui()
        self._render_chips()
        self._update_ui_state("paused")
        dataset_snapshot = list(self._initial_array)
        run_id = self._benchmark_next_run_id
        self._benchmark_next_run_id += 1
        self._benchmark_pending_run = {"dataset": dataset_snapshot, "run": run_id}
        self._benchmark_last_snapshot = None
        self._set_narration()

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
        self.sld_fps.valueChanged.connect(self._on_fps_changed)
        self.spn_fps.valueChanged.connect(self._on_fps_changed)
        self.btn_export.clicked.connect(self._on_export)
        self.btn_benchmark.clicked.connect(self._on_benchmark)
        # Arm the auto-apply debounce on genuine user edits only. textEdited
        # (unlike textChanged) does NOT fire on programmatic setText, so the
        # persisted-input restore in _restore_preferences no longer schedules a
        # 1.5s-later _set_array that would clobber a completed/in-progress run
        # (VR-1: zeroed Player._logical_accum + step_idx in the post-finish window).
        self.le_input.textEdited.connect(self._on_input_changed)
        self.le_input.editingFinished.connect(
            lambda: self._settings.setValue("viz/last_input", self.le_input.text())
        )
        self.sld_scrub.valueChanged.connect(self._on_scrub_move)
        self.btn_step_fwd.clicked.connect(self._on_step_forward)
        self.btn_step_back.clicked.connect(self._on_step_back)
        self.chk_labels.toggled.connect(self._on_labels_toggled)

    # ---------- transport wrappers

    def _transport_play(self) -> None:
        if not self._ensure_run_is_ready():
            return
        self.pane.play()
        self.txt_log.append(f"Started at {self.pane.player._visual_fps} FPS")
        LOGGER.info(
            "Start algo=%s fps=%d n=%d",
            self.title,
            self.pane.player._visual_fps,
            len(self._array),
        )
        self._update_ui_state("running")

    def _transport_toggle_pause(self) -> None:
        if (
            not self.pane.is_running
            and self._step_source is None
            and not self._ensure_run_is_ready()
        ):
            return
        self.pane.toggle_pause()
        running = self.pane.is_running
        self.txt_log.append("Resumed" if running else "Paused")
        self._update_ui_state("running" if running else "paused")

    def _transport_reset(self) -> None:
        self.pane.reset()
        if self._initial_array:
            self._set_array(self._initial_array, persist=False)
        self._step_source = None
        self.txt_log.append("Reset")
        self._update_ui_state("idle")

    def _transport_step_forward(self) -> None:
        # If we have recorded steps and haven't reached the end yet, just step forward
        if self._step_idx < len(self._steps):
            self.pane.step_forward()
            return

        # Check if we're already at the end and finished
        if (
            self._step_source is None
            and self._step_idx >= len(self._steps)
            and len(self._steps) > 0
        ):
            # We're at the end, don't restart
            return

        # Only ensure run is ready if we need to generate new steps
        if not self._ensure_run_is_ready():
            return
        self.pane.step_forward()

    def _transport_step_back(self) -> None:
        self.pane.step_back()

    def _install_shortcuts(self) -> None:
        # Only install shortcuts if we're showing controls (Single mode)
        # In Compare mode, shortcuts are handled by CompareWindow
        if not self._show_controls:
            return

        shortcuts = [
            ("S", self._transport_play),
            ("Space", self._transport_toggle_pause),
            ("R", self._on_randomize),
            ("Left", self._transport_step_back),
            ("Right", self._transport_step_forward),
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
        fps = int(self._settings.value("viz/fps", self.cfg.fps_default))
        for widget in (self.sld_fps, self.spn_fps):
            widget.blockSignals(True)
        self.sld_fps.setValue(fps)
        self.spn_fps.setValue(fps)
        for widget in (self.sld_fps, self.spn_fps):
            widget.blockSignals(False)

        last_input = self._settings.value("viz/last_input", "")
        if isinstance(last_input, bytes):
            last_input = last_input.decode()
        self.le_input.setText(str(last_input))

        preset_key = self._settings.value("viz/preset", DEFAULT_PRESET_KEY)
        if isinstance(preset_key, bytes):
            preset_key = preset_key.decode()
        idx = self.cmb_preset.findData(preset_key)
        if idx >= 0:
            self.cmb_preset.setCurrentIndex(idx)
            self._current_preset = str(preset_key)
        else:
            fallback_idx = self.cmb_preset.findData(DEFAULT_PRESET_KEY)
            if fallback_idx >= 0:
                self.cmb_preset.setCurrentIndex(fallback_idx)
            self._current_preset = DEFAULT_PRESET_KEY

        seed_value = self._settings.value("viz/seed", "")
        if seed_value not in (None, ""):
            self.le_seed.setText(str(seed_value))
            try:
                self._current_seed = int(seed_value)
            except (TypeError, ValueError):
                self._current_seed = None
        else:
            self._current_seed = None

        show_values_pref = self._settings.value("viz/show_values", 0)
        try:
            show_values = bool(int(show_values_pref))
        except (TypeError, ValueError):
            show_values = False
        self.set_show_values(show_values)

    def _persist_last_array(self, arr: list[int]) -> None:
        rendered = ",".join(str(v) for v in arr)
        self._settings.setValue("viz/last_input", rendered)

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

    def _update_ui_state(self, state: str) -> None:
        running = state == "running"
        paused = state == "paused"

        can_start_new = not running

        self.le_input.setEnabled(can_start_new)
        self.cmb_preset.setEnabled(can_start_new)
        self.le_seed.setEnabled(can_start_new)
        self.btn_random.setEnabled(can_start_new)
        self.btn_start.setEnabled(can_start_new)

        self.btn_pause.setEnabled(running or paused)

        self.btn_reset.setEnabled(can_start_new and bool(self._initial_array))

        has_steps = bool(self._steps)
        self.btn_export.setEnabled(can_start_new and has_steps)
        self.btn_benchmark.setEnabled(can_start_new)

        allow_scrub = can_start_new and has_steps
        # A dataset alone is enough for manual stepping: _transport_step_forward
        # lazy-primes via _ensure_run_is_ready, so the toolbar must agree with
        # the keyboard shortcut (Wave-3 review finding #1).
        manual_forward_available = can_start_new and (
            has_steps or self._step_source is not None or bool(self._initial_array)
        )
        self.sld_scrub.setEnabled(allow_scrub)
        self.btn_step_fwd.setEnabled(manual_forward_available)
        self.btn_step_back.setEnabled(can_start_new and self._step_idx > 0)

        # Mirror the state onto the Wave 3 toolbar actions (single mode).
        if hasattr(self, "act_play"):
            self.act_play.blockSignals(True)
            self.act_play.setChecked(running)
            self.act_play.blockSignals(False)
            self.act_play.setIcon(self._icon_pause if running else self._icon_play)
            self.act_step_fwd.setEnabled(manual_forward_available)
            self.act_step_back.setEnabled(can_start_new and self._step_idx > 0)
            self.act_to_start.setEnabled(can_start_new and bool(self._initial_array))
            self.act_to_end.setEnabled(allow_scrub)
            self.tbtn_export.setEnabled(can_start_new and has_steps)

    # ---------- state and metrics

    def _get_canvas_state(self) -> dict[str, Any]:
        # Use external_total_steps when known (algorithm complete)
        # Otherwise use the current step count
        total_steps = self._external_total_steps if self._total_steps_known else len(self._steps)

        return {
            "array": self._array,
            "highlights": self._highlights,
            "confirm": self._confirm_indices,
            "metrics": {
                "algo": self.title,
                "comparisons": self._comparisons,
                "swaps": self._swaps,
                "writes": self._writes,
                "fps": self.sld_fps.value(),
                "step_idx": self._step_idx,
                "total_steps": total_steps,
                "elapsed_s": self.pane.logical_seconds(),
                "wall_elapsed_s": self.pane.elapsed_seconds(),
                "preset": self._current_preset,
                "seed": self._current_seed,
            },
            "hud_visible": self._hud_visible,
        }

    def _set_array(self, arr: list[int], *, persist: bool = True) -> None:
        if not arr:
            raise ValueError("Array cannot be empty")
        self._stop_finish_animation()  # a reset must also cancel a live sweep
        self.pane.reset()
        self._array = list(arr)
        self._initial_array = list(arr)
        self._external_total_steps = 0
        self._precomputed_steps = None
        self._total_steps_known = False
        if persist:
            self._persist_last_array(arr)
            self._current_preset = "custom"
            self._current_seed = None
        self._highlights = {
            "compare": (),
            "swap": (),
            "pivot": (),
            "merge": (),
            "key": (),
            "shift": (),
        }
        self._confirm_indices = tuple()
        self._comparisons = 0
        self._swaps = 0
        self._writes = 0
        self._steps.clear()
        self._checkpoints.clear()
        self._step_idx = 0
        self.lst_steps.clear()
        self._append_checkpoint(0)  # checkpoint at step 0
        if persist:
            self._benchmark_last_snapshot = None
        self._benchmark_pending_run = None
        self.canvas.update()
        self._update_ui_state("idle")
        self._update_scrub_ui()
        self._render_chips()

    def _append_checkpoint(self, step_idx: int) -> None:
        # store array snapshot and metrics
        self._checkpoints.append(
            (step_idx, list(self._array), self._comparisons, self._swaps, self._writes)
        )

    # ---------- controls

    def _on_labels_toggled(self, checked: bool) -> None:
        self._show_values = bool(checked)
        self.canvas.set_show_labels(self._show_values)
        self.canvas.update()
        self._settings.setValue("viz/show_values", int(self._show_values))

    def _on_input_changed(self, text: str) -> None:
        """Start debounce timer to auto-apply input after typing stops."""
        # Restart the debounce timer - will auto-apply after user stops typing
        self._input_debounce_timer.start()

    def _try_auto_apply_input(self) -> None:
        """Attempt to parse and apply the current input text automatically."""
        # Don't auto-apply if animation is running
        if self.pane.is_running:
            return

        text = self.le_input.text().strip()
        if not text:
            return
        try:
            parsed = self._parse_input()
            if parsed and len(parsed) > 0:
                self._set_array(parsed)
        except (ValueError, TypeError):
            # Invalid input, do nothing
            pass

    def _on_randomize(self) -> None:
        try:
            import random

            n = self.cfg.default_n
            preset_key = self.cmb_preset.currentData(Qt.ItemDataRole.UserRole)
            if not isinstance(preset_key, str):
                preset_key = DEFAULT_PRESET_KEY

            seed = self._resolve_seed()
            rng = random.Random(seed)
            arr = generate_dataset(
                preset_key,
                n,
                self.cfg.min_val,
                self.cfg.max_val,
                rng,
            )
            self._current_preset = preset_key
            self._current_seed = seed
            self.le_input.clear()
            self._set_array(arr, persist=False)
            self._settings.setValue("viz/last_input", "")
            self._settings.setValue("viz/preset", preset_key)
            self._settings.setValue("viz/seed", seed)
            self.txt_log.append(f"Generated preset={preset_key} seed={seed} n={n}")
            LOGGER.info("Generated preset=%s seed=%d n=%d", preset_key, seed, n)
        except Exception as e:
            self._error(str(e))

    def _ensure_run_is_ready(self) -> bool:
        # If we already have a generator in progress, nothing to do.
        if self._step_source is not None:
            return True

        parsed = self._parse_input()

        if parsed:
            self._set_array(parsed)
            self.le_input.setText(",".join(str(x) for x in parsed))
        else:
            if self._initial_array:
                self._set_array(self._initial_array, persist=False)
            else:
                self._on_randomize()
                if not self._array:
                    return False

        self._step_source = self._generate_steps(list(self._array))
        self.pane.reset()
        self._update_ui_state("paused")
        dataset_snapshot = list(self._initial_array) if self._initial_array else list(self._array)
        run_id = self._benchmark_next_run_id
        self._benchmark_next_run_id += 1
        self._benchmark_pending_run = {"dataset": dataset_snapshot, "run": run_id}
        self._benchmark_last_snapshot = None
        return True

    def _parse_input(self) -> list[int]:
        text = self.le_input.text().strip()
        if not text:
            return []
        parts = [p for p in text.replace(" ", "").split(",") if p]
        arr = [int(p) for p in parts]
        if len(arr) > self.cfg.max_n:
            raise ValueError(f"Max length {self.cfg.max_n}, got {len(arr)}")
        return arr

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

    def _on_fps_changed(self, v: int) -> None:
        # keep slider/spin synchronized without causing recursive events
        for widget in (self.sld_fps, self.spn_fps):
            if widget.value() != v:
                widget.blockSignals(True)
                widget.setValue(v)
                widget.blockSignals(False)

        clamped = max(self.cfg.fps_min, min(self.cfg.fps_max, int(v)))
        self._settings.setValue("viz/fps", clamped)
        self.pane.set_visual_fps(clamped)

    def _on_export(self) -> None:
        if not self._steps:
            self._warn("No steps to export yet.")
            return
        options = QFileDialog.Option.DontUseNativeDialog
        filters = "CSV (*.csv);;JSON (*.json);;PNG (*.png);;GIF (*.gif)"
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export",
            "steps",
            filters,
            options=options,
        )
        if not path:
            return
        try:
            suffix = Path(path).suffix.lower()
            filter_default = {
                "CSV (*.csv)": ".csv",
                "JSON (*.json)": ".json",
                "PNG (*.png)": ".png",
                "GIF (*.gif)": ".gif",
            }
            if not suffix:
                suffix = filter_default.get(selected_filter, ".csv")
                path = f"{path}{suffix}"

            if suffix == ".csv":
                self._export_csv(path)
                summary = f"CSV ({len(self._steps)} rows)"
            elif suffix == ".json":
                self._export_json(path)
                summary = "JSON trace"
            elif suffix == ".png":
                self._export_png(path)
                summary = "PNG snapshot"
            elif suffix == ".gif":
                self._export_gif(path)
                summary = "GIF animation"
            else:
                raise ValueError(f"Unsupported export format: {suffix}")

            self.txt_log.append(f"Exported {summary} to {path}")
        except Exception as e:
            self._error(str(e))

    def _on_benchmark(self) -> None:
        try:
            rows = self._collect_benchmark_rows()
            if not rows:
                self._warn("Nothing to benchmark yet.")
                return

            options = QFileDialog.Option.DontUseNativeDialog
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Save Benchmark Results",
                "benchmark.csv",
                "CSV (*.csv)",
                options=options,
            )
            if not path:
                return
            if Path(path).suffix.lower() != ".csv":
                path = f"{path}.csv"

            with open(path, "w", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(self.BENCHMARK_COLUMNS)
                writer.writerows(rows)

            self.txt_log.append(f"Benchmark wrote {len(rows)} rows to {path}")
        except Exception as exc:
            self._error(str(exc))

    def _export_csv(self, path: str) -> None:
        with open(path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["idx", "op", "indices", "payload"])
            for idx, step in enumerate(self._steps):
                writer.writerow(
                    [
                        idx,
                        step.op,
                        ".".join(str(i) for i in step.indices),
                        "" if step.payload is None else step.payload,
                    ]
                )

    def _export_json(self, path: str) -> None:
        preset_key = self._current_preset
        preset_label = "Custom"
        if isinstance(preset_key, str) and preset_key != "custom":
            try:
                preset_label = get_preset(preset_key).label
            except KeyError:
                preset_label = preset_key
        payload = {
            "algo": self.title,
            "preset": preset_key,
            "preset_label": preset_label,
            "seed": self._current_seed,
            "config": {
                "n": len(self._array),
                "min": self.cfg.min_val,
                "max": self.cfg.max_val,
                "fps": self.sld_fps.value(),
            },
            "initial": self._initial_array,
            "steps": [self._step_to_mapping(i, step) for i, step in enumerate(self._steps)],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)

    def _export_png(self, path: str) -> None:
        pixmap = self.canvas.grab()
        pixmap.save(path, "PNG")

    def _export_gif(self, path: str) -> None:
        if not self._steps:
            raise ValueError("Run the algorithm before exporting a GIF.")

        prev_idx = self._step_idx
        indices: list[int] = []
        stride = max(1, len(self._steps) // 120)
        indices.extend(range(0, len(self._steps) + 1, stride))
        if indices[-1] != len(self._steps):
            indices.append(len(self._steps))

        frames: list[Image.Image] = []
        try:
            for idx in indices:
                self._seek(idx)
                QApplication.processEvents()
                qimage = self.canvas.grab().toImage()
                frames.append(fromqimage(qimage).convert("RGBA"))
        finally:
            self._seek(prev_idx)
            QApplication.processEvents()

        if not frames:
            raise ValueError("No frames captured for GIF export.")

        duration_ms = max(20, int(1000 / max(1, self.sld_fps.value())))
        first, *rest = frames
        first.save(
            path,
            format="GIF",
            save_all=True,
            append_images=rest if rest else [first.copy()],
            duration=duration_ms,
            loop=0,
            disposal=2,
        )

    @staticmethod
    def _step_to_mapping(idx: int, step: Step) -> dict[str, Any]:
        payload: Any = step.payload
        if isinstance(payload, tuple):
            payload = list(payload)
        return {
            "idx": idx,
            "op": step.op,
            "indices": list(step.indices),
            "payload": payload,
        }

    def _resolve_seed(self) -> int:
        import random

        seed_text = self.le_seed.text().strip()
        if seed_text:
            try:
                seed = int(seed_text)
            except ValueError as exc:
                raise ValueError("Seed must be an integer") from exc
        else:
            seed = random.SystemRandom().randint(0, 2**32 - 1)
            self.le_seed.setText(str(seed))
        self._current_seed = seed
        return seed

    def _collect_benchmark_rows(self) -> list[list[Any]]:
        row = self.get_last_run_benchmark_row()
        return [row] if row else []

    def get_last_run_benchmark_row(self, context: str = "") -> list[Any] | None:
        snapshot = self._benchmark_last_snapshot
        if not snapshot:
            return None

        dataset = list(snapshot.get("dataset", []))
        if not dataset:
            return None

        expected = sorted(dataset)
        metrics = self._measure_algorithm(self.algo_func, list(dataset), expected)

        steps_snapshot = snapshot.get("steps", 0)
        if metrics.get("steps") not in (None, steps_snapshot):
            LOGGER.warning(
                "Benchmark mismatch for %s: snapshot steps=%s, cpu steps=%s",
                self.title,
                steps_snapshot,
                metrics.get("steps"),
            )

        cpu_ms = metrics.get("duration_s", 0.0) * 1000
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
            steps_snapshot,
            snapshot.get("comparisons", 0),
            snapshot.get("swaps", 0),
            snapshot.get("writes", 0),
            f"{cpu_ms:.3f}",
            f"{logical_ms:.3f}",
            f"{wall_ms:.3f}",
            int(bool(snapshot.get("sorted", False))),
            snapshot.get("error", ""),
        ]
        return row

    @staticmethod
    def _measure_algorithm(
        algo: AlgorithmFunc, dataset: list[int], expected: list[int]
    ) -> dict[str, Any]:
        comparisons = 0
        swaps = 0
        writes = 0
        steps = 0
        start = time.perf_counter()
        error: str | None = None
        try:
            for step in algo(dataset):
                steps += 1
                if step.op in {"compare", "merge_compare"}:
                    comparisons += 1
                elif step.op == "swap":
                    swaps += 1
                elif step.op in {"set", "shift", "write"}:
                    writes += 1
        except Exception as exc:  # pragma: no cover - surfaced in benchmark CSV
            error = str(exc)
        duration = time.perf_counter() - start
        return {
            "steps": steps,
            "comparisons": comparisons,
            "swaps": swaps,
            "writes": writes,
            "duration_s": duration,
            "sorted": dataset == expected,
            "error": error or "",
        }

    # ---------- animation tick

    def _advance_step(self) -> bool:
        if self._step_source is None:
            return False
        try:
            step = next(self._step_source)
        except StopIteration:
            self._step_source = None
            # Do NOT start the finish animation here: returning False makes
            # Player._step_once call _finish(), whose _after_finish_cb is the
            # SINGLE owner of _start_finish_animation. Calling it here too
            # double-fired the finish side effects on streaming completion
            # (duplicate log + phantom benchmark snapshot; codex W3-r2).
            return False
        except Exception as exc:  # capture unexpected generator errors
            self._step_source = None
            self._error(str(exc))
            return False

        self._process_step(step)
        return True

    def _process_step(self, step: Step) -> None:
        narration = self._narrate_step(step)
        self._apply_step(step)
        self._steps.append(step)
        if len(self._steps) % self.cfg.checkpoint_stride == 0:
            self._append_checkpoint(len(self._steps))
        self._append_step_list(step)
        self._step_idx = len(self._steps)
        self._update_scrub_ui()
        self.canvas.update()
        self._render_chips()
        self._set_narration(narration)

    def _record_benchmark_snapshot(self) -> None:
        dataset = list(self._initial_array)
        if not dataset and self._benchmark_pending_run:
            dataset = list(self._benchmark_pending_run.get("dataset", []))
        if not dataset:
            return

        run_meta = self._benchmark_pending_run or {}
        run_id = run_meta.get("run")
        if run_id is None:
            run_id = self._benchmark_next_run_id
            self._benchmark_next_run_id += 1

        logical_seconds = self.pane.logical_seconds()
        wall_seconds = self.pane.elapsed_seconds()
        sorted_flag = self._array == sorted(dataset)

        self._benchmark_last_snapshot = {
            "dataset": dataset,
            "run": run_id,
            "preset": self._current_preset,
            "seed": self._current_seed,
            "steps": len(self._steps),
            "comparisons": self._comparisons,
            "swaps": self._swaps,
            "writes": self._writes,
            "logical_seconds": logical_seconds,
            "wall_seconds": wall_seconds,
            "sorted": sorted_flag,
            "error": "",
        }
        self._benchmark_pending_run = None

    def _start_finish_animation(self) -> None:
        self.txt_log.append(
            f"Finished. Comparisons={self._comparisons}, "
            f"Swaps={self._swaps}, Writes={self._writes}"
        )
        LOGGER.info(
            "Finished algo=%s comps=%d swaps=%d writes=%d",
            self.title,
            self._comparisons,
            self._swaps,
            self._writes,
        )
        if not self._external_total_steps:
            self._external_total_steps = len(self._steps)
        self._total_steps_known = True
        self._confirm_progress = 0
        self._confirm_indices = tuple()
        self._set_narration("Sort complete. Finalizing display…")

        # Update canvas to show numbers immediately
        self.canvas.update()
        self._record_benchmark_snapshot()

        # Use a new, tracked timer for the finish sweep so reset/switch can
        # kill it (Wave-3 review finding #4: an untracked timer survived
        # set_algorithm and replayed "Array sorted!" onto the fresh state).
        self._stop_finish_animation()
        finish_timer = QTimer(self)  # Parented to self for auto-cleanup
        finish_timer.timeout.connect(lambda: self._finish_tick(finish_timer))
        self._finish_timer = finish_timer
        finish_timer.start(int(1000 / 60))
        self._update_ui_state("finished")

    def _stop_finish_animation(self) -> None:
        timer = getattr(self, "_finish_timer", None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()
            self._finish_timer = None

    def _finish_tick(self, timer: QTimer) -> None:
        if self._confirm_progress < 0:
            # Sentinel: the sweep was cancelled (reset/switch) — a stale tick
            # must not resurrect highlights via negative indexing.
            timer.stop()
            timer.deleteLater()
            if getattr(self, "_finish_timer", None) is timer:
                self._finish_timer = None
            return
        if self._confirm_progress < len(self._array):
            idx = self._confirm_progress
            self._confirm_indices = tuple(list(self._confirm_indices) + [idx])
            self._confirm_progress += 1
            self.canvas.update()
        else:
            timer.stop()
            timer.deleteLater()  # Clean up the timer
            if getattr(self, "_finish_timer", None) is timer:
                self._finish_timer = None
            self._set_narration("Array sorted!")
            self._confirm_progress = -1

    def _append_step_list(self, step: Step) -> None:
        current_idx = len(self._steps)
        important_ops = {"swap", "set", "shift", "pivot", "merge_mark", "key"}
        if (
            current_idx > 1
            and (current_idx % self.STEP_LIST_SAMPLE_RATE != 0)
            and (step.op not in important_ops)
        ):
            return

        display_idx = current_idx
        text = f"{display_idx:04d} | {step.op}: {step.indices}" + (
            f" -> {step.payload}" if step.payload is not None else ""
        )
        item = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, current_idx)
        self.lst_steps.addItem(item)
        if self.lst_steps.count() > self.STEP_LIST_MAX_ITEMS:
            self.lst_steps.takeItem(0)
        self.lst_steps.scrollToBottom()

    def _apply_step(self, step: Step) -> None:
        op = step.op
        idx = step.indices
        # leave last highlight visible until we set a new one here
        if op == "compare":
            self._comparisons += 1
            self._highlights["compare"] = idx
        elif op == "swap":
            self._swaps += 1
            i, j = idx
            self._array[i], self._array[j] = self._array[j], self._array[i]
            self._highlights["swap"] = idx
            self._highlights["shift"] = ()
        elif op == "pivot":
            self._highlights["pivot"] = idx
        elif op == "merge_mark":
            lo, hi = idx
            self._highlights["merge"] = tuple(range(lo, hi + 1))
        elif op == "merge_compare":
            self._comparisons += 1
            self._highlights["compare"] = idx
            self._highlights["merge"] = (step.payload,) if isinstance(step.payload, int) else ()
        elif op == "set":
            k = idx[0]
            payload = step.payload
            if not isinstance(payload, int):
                raise ValueError("set step requires int payload")
            self._writes += 1
            self._array[k] = payload
            self._highlights["merge"] = (k,)
            self._highlights["shift"] = ()
        elif op == "shift":
            k = idx[0]
            payload = step.payload
            if not isinstance(payload, int):
                raise ValueError("shift step requires int payload")
            self._writes += 1
            self._array[k] = payload
            self._highlights["shift"] = (k,)
            self._highlights["merge"] = ()
        elif op == "write":
            k = idx[0]
            payload = step.payload
            if not isinstance(payload, int):
                raise ValueError("write step requires int payload")
            self._writes += 1
            self._array[k] = payload
            # mirror `set` highlight state so the canvas highlights the write
            self._highlights["merge"] = (k,)
            self._highlights["shift"] = ()
        elif op == "note":
            # narration-only marker: no array mutation, no highlight change
            pass
        elif op == "key":
            self._highlights["key"] = idx
        elif op == "confirm":
            pass
        else:
            raise ValueError(f"Unknown step op: {op}")

    # ---------- scrub mode

    def _update_scrub_ui(self) -> None:
        # A precomputed run has a stable denominator even while its history grows.
        total = self.total_steps() or len(self._steps)
        self.sld_scrub.blockSignals(True)
        self.sld_scrub.setRange(0, total)
        self.sld_scrub.setValue(self._step_idx)
        self.sld_scrub.blockSignals(False)
        self.lbl_scrub.setText(f"Step: {self._step_idx}/{total}")

    def _on_scrub_move(self, val: int) -> None:
        self.pane.pause()
        self._seek(val)
        self.pane.sync_to_step(self._step_idx)

    def _seek_from_shortcut(self, target_idx: int):
        self.pane.pause()
        self._seek(target_idx)
        self.pane.sync_to_step(self._step_idx)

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
        target_idx = max(0, min(len(self._steps), target_idx))

        # find nearest checkpoint <= target_idx and restore array + metrics
        ck_idx, ck_arr, ck_comps, ck_swaps, ck_writes = 0, list(self._initial_array), 0, 0, 0
        for s_idx, snap, comps, swaps, writes in self._checkpoints:
            if s_idx <= target_idx:
                ck_idx, ck_arr, ck_comps, ck_swaps, ck_writes = (
                    s_idx,
                    list(snap),
                    comps,
                    swaps,
                    writes,
                )
            else:
                break

        self._array = ck_arr
        self._comparisons = ck_comps
        self._swaps = ck_swaps
        self._writes = ck_writes
        self._confirm_indices = tuple()
        self._confirm_progress = -1
        self._highlights = {
            "compare": (),
            "swap": (),
            "pivot": (),
            "merge": (),
            "key": (),
            "shift": (),
        }

        narration = ""
        for i in range(ck_idx, target_idx):
            step = self._steps[i]
            narration = self._narrate_step(step)
            self._apply_step(step)

        self._step_idx = target_idx
        self._rebuild_step_list_after_seek(target_idx)
        self._update_scrub_ui()
        self.canvas.update()
        self._render_chips()

        if target_idx == 0:
            self._set_narration()
        else:
            if not narration and target_idx <= len(self._steps):
                last_step = self._steps[target_idx - 1]
                narration = f"Viewing {last_step.op} at {last_step.indices}."
            self._set_narration(narration)

    def _on_step_item_activated(self, item: QListWidgetItem) -> None:
        if item is None:
            return
        step_idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(step_idx, int):
            self._seek_from_shortcut(step_idx)

    def _rebuild_step_list_after_seek(self, target_idx: int) -> None:
        """Show a contiguous window of steps around the scrub target for context."""
        if not self._steps:
            self.lst_steps.clear()
            return

        total_steps = len(self._steps)
        window = min(self.STEP_LIST_MAX_ITEMS, total_steps)
        if window <= 0:
            self.lst_steps.clear()
            return

        half_window = window // 2
        start = max(0, target_idx - half_window)
        end = min(total_steps, start + window)
        if end - start < window:
            start = max(0, end - window)

        self.lst_steps.clear()
        selected_row: int | None = None

        for i in range(start, end):
            step = self._steps[i]
            text = f"{step.op}: {step.indices}"
            if step.payload is not None:
                text += f" -> {step.payload}"
            list_item = QListWidgetItem(text)
            list_item.setData(Qt.ItemDataRole.UserRole, i + 1)
            self.lst_steps.addItem(list_item)

            if i == target_idx - 1:
                selected_row = self.lst_steps.count() - 1

        if selected_row is not None and 0 <= selected_row < self.lst_steps.count():
            selected_item = self.lst_steps.item(selected_row)
            if selected_item is not None:
                self.lst_steps.setCurrentItem(selected_item)
                self.lst_steps.scrollToItem(selected_item, QListWidget.ScrollHint.PositionAtCenter)
        elif self.lst_steps.count():
            if target_idx <= 0:
                self.lst_steps.scrollToTop()
            else:
                self.lst_steps.scrollToBottom()

    # ---------- utils

    def pause_if_running(self) -> None:
        if self.pane.is_running:
            self.pane.pause()
            self.txt_log.append("Paused (auto)")
            self._update_ui_state("paused")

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
        arr = self._array
        op = step.op
        idx = step.indices
        payload = step.payload

        def safe_get(i: int) -> int | None:
            return arr[i] if 0 <= i < len(arr) else None

        try:
            if op == "compare":
                i, j = idx
                return f"Comparing {safe_get(i)} (index {i}) with " f"{safe_get(j)} (index {j})."
            if op == "merge_compare":
                i, j = idx
                dest = payload if isinstance(payload, int) else "?"
                return (
                    f"Comparing {safe_get(i)} (index {i}) with {safe_get(j)} (index {j}) "
                    f"for position {dest}."
                )
            if op == "swap":
                i, j = idx
                if payload and isinstance(payload, tuple) and len(payload) == 2:
                    val1, val2 = payload
                    return f"Swapping {val1} (index {i}) with {val2} (index {j})."
                return f"Swapping elements at indices {i} and {j}."
            if op == "set":
                k = idx[0]
                old_val = safe_get(k)
                return f"Setting index {k} from {old_val} to {payload}."
            if op == "shift":
                k = idx[0]
                return f"Shifting {payload} into index {k}."
            if op == "write":
                k = idx[0]
                return f"Writing {payload} at index {k}."
            if op == "note":
                return payload if isinstance(payload, str) else ""
            if op == "pivot":
                p = idx[0]
                return f"Selecting {safe_get(p)} at index {p} as the pivot."
            if op == "merge_mark":
                lo, hi = idx
                return f"Marking merge range {lo} – {hi}."
            if op == "key":
                if not idx:
                    return "Key placement complete."
                target = idx[0]
                return f"Tracking key {payload} (target index {target})."
            if op == "confirm" and idx:
                i = idx[0]
                return f"Confirming index {i} as sorted."
        except (IndexError, ValueError, TypeError):
            return ""

        return ""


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
