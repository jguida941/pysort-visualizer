"""Application icon builder for PySort Visualizer.

Draws the window/app icon procedurally so it stays in sync with the accent
palette and needs no binary asset. The icon is five rounded-top bars of
ascending height -- a compact "bar chart" mark for the sorting visualizer.
"""

from __future__ import annotations

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)

_ICON_SIZE = 256
_BAR_COUNT = 5
_GAP = 12
_MARGIN = 40
_GRADIENT_TOP = "#2d7dd8"
_GRADIENT_BOTTOM = "#6bb1ff"


def build_app_icon() -> QIcon:
    """Return the application icon: five rounded-top ascending bars.

    A 256px transparent pixmap holding five bars of increasing height filled
    with a vertical accent gradient (``#2d7dd8`` -> ``#6bb1ff``), separated by
    12px gaps, each with a rounded top sitting on a shared baseline.
    """
    pixmap = QPixmap(_ICON_SIZE, _ICON_SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)

    gradient = QLinearGradient(0.0, float(_MARGIN), 0.0, float(_ICON_SIZE - _MARGIN))
    gradient.setColorAt(0.0, QColor(_GRADIENT_TOP))
    gradient.setColorAt(1.0, QColor(_GRADIENT_BOTTOM))
    painter.setBrush(QBrush(gradient))

    usable = _ICON_SIZE - 2 * _MARGIN
    bar_width = (usable - _GAP * (_BAR_COUNT - 1)) / _BAR_COUNT
    baseline = float(_ICON_SIZE - _MARGIN)
    min_height = usable * 0.30
    max_height = float(usable)

    for i in range(_BAR_COUNT):
        fraction = i / (_BAR_COUNT - 1)
        height = min_height + (max_height - min_height) * fraction
        x = _MARGIN + i * (bar_width + _GAP)
        top = baseline - height
        radius = min(bar_width / 3.0, height / 2.0)

        path = QPainterPath()
        path.moveTo(QPointF(x, baseline))
        path.lineTo(QPointF(x, top + radius))
        path.quadTo(QPointF(x, top), QPointF(x + radius, top))
        path.lineTo(QPointF(x + bar_width - radius, top))
        path.quadTo(QPointF(x + bar_width, top), QPointF(x + bar_width, top + radius))
        path.lineTo(QPointF(x + bar_width, baseline))
        path.closeSubpath()
        painter.drawPath(path)

    painter.end()
    return QIcon(pixmap)
