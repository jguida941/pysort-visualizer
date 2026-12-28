"""An edit in the data fields that is not on screen yet."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QObject, QTimer


class PendingEdit(QObject):
    """Decide when the data fields replace the array on screen.

    An edit is waiting while the fields differ from what they said when the array on
    screen was applied. It is applied after a pause in typing, or at once when
    something needs the array. Undoing an edit leaves nothing to apply.
    """

    DELAY_MS = 1500

    def __init__(
        self,
        fields: Callable[[], tuple[str, ...]],
        on_delay: Callable[[], None],
        parent: QObject,
    ) -> None:
        super().__init__(parent)
        self._fields = fields
        self._applied = fields()
        self._last = -1
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(self.DELAY_MS)
        self.timer.timeout.connect(on_delay)

    @property
    def waiting(self) -> bool:
        return self._fields() != self._applied

    def asks_for(self, index: int) -> bool:
        """Whether field ``index`` was changed, or was the last one that was edited."""
        return index == self._last or self._fields()[index] != self._applied[index]

    def note(self, index: int = -1) -> None:
        """Field ``index`` was edited: start the delay again, or stop it if that was undone."""
        self._last = index
        if self.waiting:
            self.timer.start()
        else:
            self.timer.stop()

    def applied(self) -> None:
        """The fields now describe the array on screen."""
        self._applied = self._fields()
        self._last = -1
        self.timer.stop()
