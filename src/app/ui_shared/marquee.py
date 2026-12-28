"""Animated sorting marquee for the launcher home screen.

``SortingMarquee`` is a thin decorative banner that continuously animates an
insertion sort. It drives the registry's insertion-sort step generator directly
(no ``AlgorithmVisualizerBase``) and mirrors each mutating step onto a working
copy of the bar heights so the drawing stays in sync with the algorithm. When
the array is sorted it holds briefly, reshuffles with its seeded RNG, and loops.
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from PyQt6.QtCore import QRectF, QTimer
from PyQt6.QtGui import QColor, QHideEvent, QPainter, QPaintEvent, QShowEvent
from PyQt6.QtWidgets import QSizePolicy, QWidget

from app.algos.registry import REGISTRY, load_all_algorithms
from app.core.step import Step
from app.ui_shared.design_system import Theme

# Ensure "Insertion Sort" is registered before the first generator is built.
load_all_algorithms()

_BAR_COUNT = 40
_TICK_MS = 90
_HOLD_MS = 2000
_MARQUEE_HEIGHT = 120
_SEED = 7
_ACTIVE_ALPHA = 1.0
_IDLE_ALPHA = 0.35
_ALGORITHM = "Insertion Sort"


class SortingMarquee(QWidget):
    """Continuously animates an insertion sort as a slim banner of bars."""

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._rng = random.Random(_SEED)
        self._values = list(range(1, _BAR_COUNT + 1))
        self._rng.shuffle(self._values)
        self._active: set[int] = set()

        self.setFixedHeight(_MARQUEE_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._timer = QTimer(self)
        self._timer.setInterval(_TICK_MS)
        self._timer.timeout.connect(self._tick)

        self._generator: Iterator[Step] = self._new_generator()

    def _new_generator(self) -> Iterator[Step]:
        """Build a fresh insertion-sort generator over a copy of the values."""
        return REGISTRY[_ALGORITHM](list(self._values))

    def set_theme(self, theme: Theme) -> None:
        """Recolor the marquee live for a new theme."""
        self._theme = theme
        self.update()

    def _apply_step(self, step: Step) -> None:
        """Apply one step to the working copy, mirroring the algorithm."""
        op = step.op
        if op == "swap":
            i, j = step.indices
            self._values[i], self._values[j] = self._values[j], self._values[i]
        elif op in ("shift", "write", "set"):
            k = step.indices[0]
            self._values[k] = step.payload
        # compare / key / pivot / merge_compare / merge_mark / confirm / note are
        # highlight-only operations that do not mutate the array.
        self._active = set(step.indices)

    def _tick(self) -> None:
        try:
            step = next(self._generator)
        except StopIteration:
            self._timer.stop()
            self._active = set()
            self.update()
            QTimer.singleShot(_HOLD_MS, self._restart)
            return
        self._apply_step(step)
        self.update()

    def _restart(self) -> None:
        # Showing the strip again during the pause starts a second one.
        if not self.isVisible() or self._timer.isActive():
            return
        self._rng.shuffle(self._values)
        self._generator = self._new_generator()
        self._active = set()
        self.update()
        self._timer.start()

    def showEvent(self, event: QShowEvent | None) -> None:
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event: QHideEvent | None) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event: QPaintEvent | None) -> None:
        count = len(self._values)
        if count == 0:
            return
        width = self.width()
        height = self.height()
        if width <= 0 or height <= 0:
            return

        painter = QPainter(self)
        max_val = max(self._values)
        slot = width / count
        bar_width = max(1.0, slot * 0.6)
        base = QColor(self._theme.accent)
        for index, value in enumerate(self._values):
            bar_height = (value / max_val) * (height - 4)
            x = index * slot + (slot - bar_width) / 2.0
            y = height - bar_height
            color = QColor(base)
            color.setAlphaF(_ACTIVE_ALPHA if index in self._active else _IDLE_ALPHA)
            painter.fillRect(QRectF(x, y, bar_width, bar_height), color)
        painter.end()
