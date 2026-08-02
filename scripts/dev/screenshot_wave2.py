"""Offscreen screenshot helper for the Wave 2 redesign.

Builds the launcher and the single/compare windows in both themes and saves
``.png`` grabs to a directory (argv[1], default the scratchpad). Run with
``QT_QPA_PLATFORM=offscreen``. This backs a Wave 2 gate: every window must
render in both themes, so any construction/grab failure is reported and the
process exits non-zero rather than silently skipping.

Usage:
    QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/dev/screenshot_wave2.py [out_dir]
"""

from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QMainWindow, QWidget

from app.app import LauncherWindow
from app.ui_shared.constants import APP_DOMAIN, APP_NAME, ORG_NAME
from app.ui_shared.design_system import theme_for_settings
from app.ui_shared.professional_theme import apply_app_theme

_DEFAULT_DIR = Path(
    "/private/tmp/claude-501/-Users-jguida941-Clones-pysort-visualizer/"
    "33d33b9d-c6c2-4ceb-8313-64e6dd4cfc96/scratchpad"
)
_THEMES = (("dark", "midnight"), ("high-contrast", "paper"))


def _grab(widget: QWidget, path: Path) -> None:
    # QPixmap.save reports most write failures via a False return, not an
    # exception — treat that as a hard failure so the gate cannot silently
    # "save" nothing (Wave-2 review round-2 finding).
    if not widget.grab().save(str(path)):
        raise RuntimeError(f"QPixmap.save failed for {path}")


def _make_child(window_cls: type[QMainWindow]) -> QMainWindow:
    # on_home is the pinned cross-worker contract (contract 3), keyword-only on
    # the concrete window classes but not on the QMainWindow base type.
    return window_cls(on_home=lambda: None)  # type: ignore[call-arg]


def main() -> None:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else _DEFAULT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv[:1])
    app.setOrganizationDomain(APP_DOMAIN)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion("0.1.0")

    settings = QSettings(ORG_NAME, APP_NAME)
    original = settings.value("ui/theme")

    skipped: list[str] = []
    for literal, label in _THEMES:
        settings.setValue("ui/theme", literal)
        settings.sync()
        apply_app_theme(app, theme_for_settings(literal))

        launcher = LauncherWindow()
        launcher.resize(960, 680)
        launcher.show()
        app.processEvents()
        _grab(launcher, out_dir / f"launcher_{label}.png")
        launcher.hide()
        print(f"saved launcher_{label}.png")

        for name, importer in (
            ("single", _import_single),
            ("compare", _import_compare),
        ):
            try:
                child = _make_child(importer())
                child.resize(1120, 780)
                child.show()
                app.processEvents()
                _grab(child, out_dir / f"{name}_{label}.png")
                child.hide()
                print(f"saved {name}_{label}.png")
            except Exception as exc:
                skipped.append(f"{name}_{label}")
                print(f"FAILED {name}_{label}: {exc!r}")

    if original is None:
        settings.remove("ui/theme")
    else:
        settings.setValue("ui/theme", original)
    settings.sync()

    # This helper backs a Wave 2 gate: a window that fails to construct or grab
    # must surface as a non-zero exit, never a silent "skip".
    if skipped:
        print(f"SCREENSHOT GATE FAILED: {len(skipped)} window(s) did not render: {skipped}")
        sys.exit(1)


def _import_single() -> type[QMainWindow]:
    from app.ui_single.window import SuiteWindow

    return SuiteWindow


def _import_compare() -> type[QMainWindow]:
    from app.ui_compare.window import CompareWindow

    return CompareWindow


if __name__ == "__main__":
    main()
