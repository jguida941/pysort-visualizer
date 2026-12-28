"""One identity for the saved settings, and safe ways to read them."""

from __future__ import annotations

from PyQt6.QtCore import QCoreApplication, QSettings

from app.ui_shared.constants import APP_DOMAIN, APP_NAME, ORG_NAME


def set_app_identity(app: QCoreApplication) -> None:
    """Make ``QSettings()`` the same store as ``QSettings(ORG_NAME, APP_NAME)``.

    No organization domain is set. On macOS Qt would name the file after the domain,
    and ``QSettings()`` would then be a second, separate store.
    """
    app.setOrganizationDomain("")
    app.setOrganizationName(ORG_NAME)
    app.setApplicationName(APP_NAME)


def adopt_domain_settings() -> None:
    """Copy what earlier versions saved under the domain on macOS. Never overwrite."""
    old = QSettings(APP_DOMAIN, APP_NAME)
    old.setFallbacksEnabled(False)
    current = QSettings(ORG_NAME, APP_NAME)
    current.setFallbacksEnabled(False)
    for key in old.allKeys():
        if key.startswith(("viz/", "single/", "config/")) and not current.contains(key):
            current.setValue(key, old.value(key))


def read_text(settings: QSettings, key: str, default: str = "") -> str:
    value = settings.value(key, default)
    if isinstance(value, bytes):
        value = value.decode()
    return default if value is None else str(value)


def read_int(settings: QSettings, key: str, default: int) -> int:
    """A saved number, or ``default`` when the saved value is not a number."""
    try:
        return int(settings.value(key, default))
    except (TypeError, ValueError):
        return default


def has_session(settings: QSettings) -> bool:
    """Whether the Single Visualizer has something to resume."""
    return settings.contains("viz/last_input") or settings.contains("viz/preset")
