"""The seed for the next generated array, as both modes ask for it."""

from __future__ import annotations

import random

from PyQt6.QtWidgets import QLineEdit

from app.core.run import parse_seed


class SeedField:
    """A blank seed is automatic: each new array gets a new one, which the field then shows.

    A seed that was entered stays in use until the field changes.
    """

    def __init__(self, edit: QLineEdit) -> None:
        self._edit = edit
        self._drawn: str | None = None  # what the field says, if nobody entered it
        self._unused = False
        edit.textEdited.connect(self._on_entered)

    @property
    def automatic(self) -> bool:
        return self._edit.text() == self._drawn

    def take(self) -> int:
        """The seed for a new array. Raises ``ValueError`` for text that is not a seed."""
        seed = parse_seed(self._edit.text())
        if seed is None or (self.automatic and not self._unused):
            seed = random.SystemRandom().randint(0, 2**32 - 1)
            self._drawn = str(seed)
            self._edit.setText(self._drawn)
        self._unused = False
        return seed

    def restore(self, text: str, automatic: bool) -> None:
        """Show a saved seed. An automatic one gives its array back once."""
        self._edit.setText(text)
        self._drawn, self._unused = text if automatic else None, automatic

    def _on_entered(self) -> None:
        self._drawn = None
