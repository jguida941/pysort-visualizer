import os
from collections.abc import Generator
from pathlib import Path
from typing import cast

import pytest
from PyQt6.QtCore import QEventLoop, QSettings, QTimer
from PyQt6.QtWidgets import QApplication

from app.ui_shared import constants

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# The tests save under a name of their own, one per process. They never read or change
# the settings of the installed app. This must run before any window module is imported.
constants.ORG_NAME = f"{constants.ORG_NAME}.tests-{os.getpid()}"

from app.ui_shared.settings import set_app_identity  # noqa: E402

# ---------------------------------------------------------------------------
# Collection quarantine (Phase 0.5 gate-hygiene debt).
#
# These modules break ``pytest`` *collection* for the whole suite, which makes
# a plain ``pytest -q`` / ``pytest --collect-only`` hang or segfault:
#   * final_test.py, test_fixed_shortcuts.py, test_shortcuts_debug.py
#       call ``app.exec()`` at module-import time -> collection blocks forever
#       on the Qt event loop.
#   * test_ui_launch.py builds real UI windows at module-import time and
#       segfaults the shared session QApplication.
# Quarantining them here lets collection complete. Per-file rehabilitation is
# tracked as Phase 0.5 debt. Keep this list in sync with ``QUARANTINED`` in
# scripts/dev/gate.py -- the per-file gate runner skips the exact same modules.
# ---------------------------------------------------------------------------
collect_ignore = [
    "final_test.py",
    "test_fixed_shortcuts.py",
    "test_shortcuts_debug.py",
    "test_ui_launch.py",
]


@pytest.fixture(scope="session")
def qapp() -> Generator[QApplication, None, None]:
    instance = QApplication.instance()
    app = cast(QApplication, instance) if instance is not None else QApplication([])
    set_app_identity(app)
    yield app
    settings = QSettings(constants.ORG_NAME, constants.APP_NAME)
    settings.clear()
    settings.sync()
    Path(settings.fileName()).unlink(missing_ok=True)


@pytest.fixture()
def qtbot(qapp: QApplication):  # type: ignore[override]
    class _QtBot:
        def __init__(self, app: QApplication) -> None:
            self._app = app

        def wait(self, ms: int) -> None:
            loop = QEventLoop()
            timer = QTimer()
            timer.setSingleShot(True)
            timer.timeout.connect(loop.quit)
            timer.start(ms)
            loop.exec()

    return _QtBot(qapp)
