"""The test gate fails when it should."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "dev" / "gate.py"


@pytest.fixture
def gate(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("gate_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "gate_script", module)
    spec.loader.exec_module(module)
    (tmp_path / "tests").mkdir()
    monkeypatch.setattr(module, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(module, "TESTS_DIR", tmp_path / "tests")
    baseline = tmp_path / "baseline.json"

    def write(name, body):
        (tmp_path / "tests" / name).write_text(body)

    write.folder = tmp_path / "tests"

    def run(*options):
        return module.main(["--baseline", str(baseline), *options])

    return write, run


GOOD, BAD = "def test_x():\n    assert True\n", "def test_x():\n    assert False\n"


def test_an_unchanged_suite_passes(gate):
    write, run = gate
    write("test_a.py", GOOD)
    write("test_known.py", BAD)
    assert run("--update-baseline") == 0
    assert run() == 0


def test_a_new_failure_is_noticed(gate):
    write, run = gate
    write("test_a.py", GOOD)
    run("--update-baseline")
    write("test_a.py", BAD)
    assert run() != 0


def test_a_repaired_test_must_leave_the_list_of_known_failures(gate, capsys):
    """While it is on the list, breaking it again would pass."""
    write, run = gate
    write("test_a.py", BAD)
    run("--update-baseline")
    write("test_a.py", GOOD)
    assert run() != 0 and "--update-baseline" in capsys.readouterr().out
    run("--update-baseline")
    write("test_a.py", BAD)
    assert run() != 0


def test_missing_tests_are_not_a_pass(gate):
    write, run = gate
    write("test_a.py", GOOD)
    run("--update-baseline")
    write("test_a.py", "")
    assert run() != 0
    write("test_a.py", GOOD)
    write("test_b.py", GOOD)
    run("--update-baseline")
    write.folder.joinpath("test_b.py").unlink()
    assert run() != 0, "a test file is gone"
    write.folder.joinpath("test_a.py").unlink()
    assert run() != 0, "no test ran at all"
