"""All windows keep their settings in one place, so that a session can be resumed."""

from __future__ import annotations

import pytest
from PyQt6.QtCore import QSettings

import app.app as launcher
from app.ui_shared.constants import APP_NAME, ORG_NAME


@pytest.fixture
def identity(qapp):
    """Give the application back the name that the other tests expect."""
    before = qapp.organizationDomain(), qapp.organizationName(), qapp.applicationName()
    yield qapp
    qapp.setOrganizationDomain(before[0])
    qapp.setOrganizationName(before[1])
    qapp.setApplicationName(before[2])


def test_the_started_app_has_one_settings_file(identity, monkeypatch):
    files = []

    class Window:
        def show(self):
            files.extend([QSettings().fileName(), QSettings(ORG_NAME, APP_NAME).fileName()])

    monkeypatch.setattr(launcher, "QApplication", lambda _argv: identity)
    monkeypatch.setattr(launcher, "LauncherWindow", Window)
    monkeypatch.setattr(launcher, "apply_app_theme", lambda *_args: None)
    monkeypatch.setattr(launcher, "adopt_domain_settings", lambda: None, raising=False)
    monkeypatch.setattr(identity, "exec", lambda: 0, raising=False)
    monkeypatch.setattr(launcher.sys, "exit", lambda _code: None)
    launcher.main()
    assert len(files) == 2 and files[0] == files[1]


def test_resume_is_offered_as_soon_as_there_is_a_session(qapp, tmp_path, monkeypatch):
    path = str(tmp_path / "settings.ini")

    def settings(*_args):
        return QSettings(path, QSettings.Format.IniFormat)

    monkeypatch.setattr(launcher, "QSettings", settings)
    window = launcher.LauncherWindow()
    window.show()
    assert not window._resume_button.isVisible()
    settings().setValue("viz/last_input", "5,2,9")
    window._show_home()
    assert window._resume_button.isVisible()
    window.close()


def test_settings_of_earlier_versions_are_kept(tmp_path, monkeypatch):
    from app.ui_shared import settings as module

    def store(organization, _application):
        return QSettings(str(tmp_path / f"{organization}.ini"), QSettings.Format.IniFormat)

    monkeypatch.setattr(module, "QSettings", store)
    old, new = store(module.APP_DOMAIN, APP_NAME), store(ORG_NAME, APP_NAME)
    for key, value in {"viz/fps": 11, "viz/seed": 5, "ui/theme": "dark"}.items():
        old.setValue(key, value)
    new.setValue("viz/seed", 7)
    old.sync(), new.sync()
    module.adopt_domain_settings()
    new = store(ORG_NAME, APP_NAME)
    assert int(new.value("viz/fps")) == 11, "a setting that only the old file has is copied"
    assert int(new.value("viz/seed")) == 7, "a newer setting is never overwritten"
    assert not new.contains("ui/theme"), "the theme never was in the old file"
