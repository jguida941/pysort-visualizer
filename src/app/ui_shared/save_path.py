"""The file a save dialog means."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import QMessageBox, QWidget


def with_ending(parent: QWidget, chosen: str, ending: str) -> Path | None:
    """Return ``chosen`` with ``ending``, or ``None`` if its file must be kept.

    The dialog has already asked about replacing the file that was typed. Adding the
    ending can name another file that exists, so that one is asked about here.
    """
    path = Path(chosen)
    if path.suffix.lower() == ending:
        return path
    path = path.with_name(path.name + ending)
    return path if not path.exists() or _may_replace(parent, path) else None


def _may_replace(parent: QWidget, path: Path) -> bool:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("Overwrite File?")
    box.setText(f"{path.name} already exists.\nDo you want to replace it?")
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    box.setDefaultButton(QMessageBox.StandardButton.No)
    return box.exec() == QMessageBox.StandardButton.Yes
