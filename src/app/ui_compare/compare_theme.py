"""Compatibility shim for compare-mode theming.

Compare mode no longer owns a separate stylesheet: its chrome is covered by
the unified app-wide sheet in ``app.ui_shared.professional_theme`` applied via
``apply_app_theme``. The names below are retained for import compatibility.
"""

from __future__ import annotations

from typing import Any

from ..ui_shared.design_system import theme_for_settings
from ..ui_shared.professional_theme import generate_stylesheet


def generate_compare_stylesheet(theme: str = "dark") -> str:
    """Deprecated wrapper - delegates to the unified app stylesheet.

    ``theme`` is a legacy stored literal ("dark" / "high-contrast"); it is
    mapped to a Theme through ``theme_for_settings``.
    """
    return generate_stylesheet(theme_for_settings(theme))


def apply_compare_theme(widget: Any, theme: str = "dark") -> None:
    """Deprecated no-op.

    Superseded by the app-wide sheet (``apply_app_theme``), which styles all
    compare chrome. Retained for import compatibility only.
    """
    return
