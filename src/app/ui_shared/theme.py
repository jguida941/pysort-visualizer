from __future__ import annotations


def apply_global_tooltip_theme(theme: str) -> None:
    """Deprecated inert shim.

    Tooltip theming is now folded into the app-wide stylesheet emitted by
    ``professional_theme.apply_app_theme`` (the single QApplication stylesheet
    owner). Kept as a no-op for import compatibility; callers may be removed.
    """
    return
