"""scripts/run.py starts the app from any state its environment can be left in.

Each test runs the real script in a small project with real environments. It looks at
what happened: which Python ran the app, what the user was told, and which files remain.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "run.py"
BIN, EXE = ("Scripts", ".exe") if os.name == "nt" else ("bin", "")
APP = """import pathlib, sys
pathlib.Path(__file__).with_name("ran.txt").write_text(f"{sys.version_info[0]}.{sys.version_info[1]} {sys.prefix}", encoding="utf-8")
"""
# What makes a Python report another version, in the launcher or inside an environment.
OLD = "import sys; sys.version_info = (3, 9, 6, 'final', 0)\n"
# A volume that is mounted read-only gives another error than a folder without the permission.
READ_ONLY = """import errno, pathlib
def refuse(*args, **kwargs):
    raise OSError(errno.EROFS, "Read-only file system")
pathlib.Path.write_text = pathlib.Path.unlink = refuse
"""


def older_python():
    """A real Python that cannot make an environment for PySort, if there is one."""
    ask = "import sys; sys.exit(not (3, 8) <= sys.version_info[:2] < (3, 10))"
    for name in ("python3.9", "python3.8", "/usr/bin/python3"):
        path = shutil.which(name)
        if path and subprocess.call([path, "-Ic", ask]) == 0:
            return path
    return None


def newer_python():
    """A Python whose venv also writes ``.gitignore``, if there is one."""
    if sys.version_info >= (3, 13):
        return sys.executable
    ask = "import ensurepip, sys; sys.exit(sys.version_info < (3, 13))"
    for name in ("python3.13", "python3.14", "python3.15"):
        path = shutil.which(name)
        if path and subprocess.call([path, "-Ic", ask]) == 0:
            return path
    return None


@pytest.fixture(scope="module")
def started_once(tmp_path_factory):
    """A project whose app has started once. Tests work on copies of it."""
    project = tmp_path_factory.mktemp("first") / "app"
    (project / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, project / "scripts" / "run.py")
    (project / "main.py").write_text(APP)
    (project / "requirements.txt").write_text("")
    result = start(project)
    assert result.code == 0 and result.version == sys.version_info[:2], result.output
    # Nothing may still lead to the folder in which the environment was made.
    return project.rename(project.with_name("kept"))


@pytest.fixture
def project(started_once, tmp_path):
    copy = tmp_path / "app"
    shutil.copytree(started_once, copy, symlinks=True)
    (copy / "ran.txt").unlink()
    return copy


def clean(variables=None):
    """The environment variables without those that steer Python or pip."""
    kept = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "PIP_"))}
    return {**kept, **(variables or {})}


def start(project, *, python=sys.executable, first="", variables=None):
    """Run the script with ``python``. The code in ``first`` runs before it, in the same process."""
    script = str(project / "scripts" / "run.py")
    command = [python, script]
    if first:
        run = f"import runpy; runpy.run_path({script!r}, run_name='__main__')"
        command = [python, "-c", first + run]
    done = subprocess.run(
        command, capture_output=True, text=True, timeout=100, cwd=project, env=clean(variables)
    )
    ran = project / "ran.txt"
    version, prefix = (
        ran.read_text(encoding="utf-8").split(" ", 1) if ran.exists() else (None, None)
    )
    return SimpleNamespace(
        code=done.returncode,
        output=done.stdout + done.stderr,
        version=tuple(map(int, version.split("."))) if version else None,
        prefix=prefix,
    )


def site_packages(project):
    return next((project / ".venv").glob("**/site-packages"))


def ask_for_an_installation(project):
    for marker in (project / ".venv").rglob(".deps-installed"):
        marker.unlink()


def make_a_package(project, name, version="1.0", *, needs=(), files=None):
    wheel = project / f"{name}-{version}-py3-none-any.whl"
    info = f"{name}-{version}.dist-info"
    requires = "Provides-Extra: more\n" + "".join(f"Requires-Dist: {each}\n" for each in needs)
    files = {
        f"{name}/__init__.py": f"version = '{version}'\n",
        **(files or {}),
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n{requires}",
        f"{info}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    record = "".join(f"{file},,\n" for file in [*files, f"{info}/RECORD"])
    with zipfile.ZipFile(wheel, "w") as archive:
        for file, text in {**files, f"{info}/RECORD": record}.items():
            archive.writestr(file, text)
    return wheel


def require_a_package(project, name="needed", version="1.0", **more):
    """A requirement that needs no network, and an app that needs it. Returns its file."""
    wheel = make_a_package(project, name, version, **more)
    (project / "requirements.txt").write_text(f"{wheel}\n")
    (project / "main.py").write_text(f"import {name}\nassert {name}.version == '{version}'\n" + APP)
    ask_for_an_installation(project)
    return wheel


def everything(folder):
    """Every file and folder, without the caches that Python makes when it imports."""
    places = [p for p in folder.rglob("*") if "__pycache__" not in p.parts]
    return {p: p.read_bytes() if p.is_file() else None for p in places}


def contents(folder):
    return sorted(p.read_bytes() for p in folder.rglob("*") if p.is_file() and not p.is_symlink())


def test_the_next_start_uses_the_same_environment(project):
    before = contents(project / ".venv")
    result = start(project)
    assert result.code == 0 and Path(result.prefix).samefile(project / ".venv")
    assert contents(project / ".venv") == before


@pytest.mark.parametrize("left", ["an empty folder", "no pip", "no python"])
def test_an_interrupted_first_start_is_repaired(project, left):
    environment = project / ".venv"
    ask_for_an_installation(project)
    if left == "an empty folder":
        shutil.rmtree(environment)
        environment.mkdir()
    elif left == "no pip":
        for part in site_packages(project).glob("pip*"):
            shutil.rmtree(part)
    else:
        for python in (environment / BIN).glob("python*"):
            python.unlink()
    (environment / "notes.txt").write_text("mine")
    result = start(project)
    assert result.code == 0 and result.version == sys.version_info[:2], result.output
    assert (environment / "notes.txt").read_text() == "mine"


def damage_pip(project, how):
    """Leave pip as an interrupted installation or a lost file does."""
    packages = site_packages(project)
    if how in ("a part is missing", "files of another version", "another pip on PYTHONPATH"):
        shutil.rmtree(packages / "pip" / "_vendor" / "resolvelib")
        if how == "files of another version":  # a folder there hides the module of that name
            (packages / "pip" / "_internal" / "build_env").mkdir(exist_ok=True)
            (packages / "pip" / "_internal" / "build_env" / "__init__.py").write_text("")
        return
    (record,) = packages.glob("pip-*.dist-info")
    shutil.rmtree(record)
    if how == "only the first files":  # the commands are made after the files
        for command in (project / ".venv" / BIN).glob("pip*"):
            command.unlink()
        for part in (packages / "pip").iterdir():
            if part.is_dir():
                shutil.rmtree(part)
    else:
        assert how == "an empty record"
        record.mkdir()
        shutil.rmtree(packages / "pip" / "_internal")


@pytest.mark.parametrize(
    "how",
    [
        "only the first files",
        "a part is missing",
        "an empty record",
        "files of another version",
        "another pip on PYTHONPATH",
    ],
)
def test_an_incomplete_pip_is_replaced_and_nothing_else(project, tmp_path, how):
    ask_for_an_installation(project)
    variables = {}
    if how == "another pip on PYTHONPATH":  # does not count as the environment's pip
        for part in site_packages(project).glob("pip*"):
            shutil.copytree(part, tmp_path / "path" / part.name)
        variables["PYTHONPATH"] = str(tmp_path / "path")
    commands = sorted(p.name for p in (project / ".venv" / BIN).glob("pip*"))
    damage_pip(project, how)
    packages = site_packages(project)
    other = packages / "tool" / "site-packages" / "pip"
    older = packages.parent.parent / "python3.9" / "site-packages"
    mine = [
        project / ".venv" / "notes.txt",
        packages / "pipeline" / "a.py",
        other / "a.py",
        older / "pip" / "a.py",
        older / "pip-21.0.dist-info" / "RECORD",
    ]
    for file in mine:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("mine")
    config = project / ".venv" / "pyvenv.cfg"  # also says which Python the environment has
    config.write_text(config.read_text() + "note = mine\n")
    before = config.read_text()
    result = start(project, variables=variables)
    assert result.code == 0 and Path(result.prefix).samefile(project / ".venv"), result.output
    assert [file.exists() and file.read_text() for file in mine] == ["mine"] * 5
    assert config.read_text() == before
    assert (packages / "pip" / "_vendor" / "resolvelib").exists()
    assert sorted(p.name for p in (project / ".venv" / BIN).glob("pip*")) == commands != []


@pytest.mark.parametrize(
    "obstacle", ["a variable", "a file of the environment", "a file that is named"]
)
def test_a_working_pip_is_not_replaced_when_something_else_stops_it(project, tmp_path, obstacle):
    require_a_package(project)
    mark = site_packages(project) / "pip" / "mark.txt"
    mark.write_text("the same pip")
    setting = "[install]\nuser = true\n"  # pip refuses this in an environment
    file = tmp_path / "pip.conf"
    variables = {}
    if obstacle == "a variable":
        variables["PIP_USER"] = "1"
    elif obstacle == "a file of the environment":
        file = project / ".venv" / ("pip.ini" if os.name == "nt" else "pip.conf")
        file.write_text(setting)
    else:
        file.write_text(setting)
        variables["PIP_CONFIG_FILE"] = str(file)
    assert start(project, variables=variables).code != 0, "nothing stopped pip"
    assert mark.exists()
    file.unlink(missing_ok=True)
    assert start(project).code == 0 and mark.exists()


def test_pythonpath_does_not_reach_pip(project, tmp_path):
    ask_for_an_installation(project)
    mark = site_packages(project) / "pip" / "mark.txt"
    mark.write_text("the same pip")
    (tmp_path / "logging.py").write_text("raise RuntimeError('not the real module')\n")
    result = start(project, variables={"PYTHONPATH": str(tmp_path)})
    assert result.code == 0 and mark.exists(), result.output


def test_an_environment_made_by_hand_keeps_its_files(project):
    ask_for_an_installation(project)
    note = site_packages(project) / "note.txt"
    note.write_text("mine")
    assert start(project).code == 0
    assert note.read_text() == "mine"


def test_the_project_folder_can_be_moved(project):
    """``project`` is not where its environment was made."""
    ask_for_an_installation(project)
    result = start(project)
    assert result.code == 0 and Path(result.prefix).samefile(project / ".venv"), result.output


def test_a_python_that_is_too_old_is_refused(project):
    shutil.rmtree(project / ".venv")
    result = start(project, first=OLD)
    assert result.code != 0 and result.version is None
    assert "3.10" in result.output and "Traceback" not in result.output
    assert not (project / ".venv").exists()


@pytest.mark.parametrize("part", ["packages", "commands", "pip", "record", "a folder in pip"])
def test_a_broken_pip_outside_the_environment_is_not_touched(project, tmp_path, part):
    ask_for_an_installation(project)
    damage_pip(project, "a part is missing")
    packages = site_packages(project)
    place = {
        "packages": packages,
        "commands": project / ".venv" / BIN,
        "pip": packages / "pip",
        "record": next(packages.glob("pip-*.dist-info")),
        "a folder in pip": packages / "pip" / "_vendor",
    }[part]
    outside = project / ".venv-outside" / place.name  # the name begins like the environment's
    outside.parent.mkdir()
    place.rename(outside)
    place.symlink_to(outside)
    before = {p: p.read_bytes() for p in outside.rglob("*") if p.is_file()}
    result = start(project)
    assert {p: p.read_bytes() for p in outside.rglob("*") if p.is_file()} == before
    if "pip" in part or part == "record":  # it gets a pip of its own in place of the link
        assert result.code == 0 and not place.is_symlink(), result.output
    else:
        assert result.code != 0 and "did not change" in result.output, result.output


@pytest.mark.parametrize("part", ["commands", "library", "configuration", "activate"])
def test_making_the_environment_again_changes_nothing_outside(project, tmp_path, part):
    packages = site_packages(project)
    if part == "commands":
        place = project / ".venv" / BIN
        (project / ".venv" / "pyvenv.cfg").unlink()
        for file in place.glob("[Aa]ctivate*"):
            file.unlink()
    elif part == "configuration":
        place = project / ".venv" / "pyvenv.cfg"
        shutil.rmtree(project / ".venv" / BIN)
    elif part == "activate":
        place = project / ".venv" / BIN / "activate"
        place.write_text(place.read_text() + "# a line of the user\n")
        (project / ".venv" / "pyvenv.cfg").unlink()
    else:
        place = packages.parents[0 if os.name == "nt" else 1]
        (record,) = packages.glob("pip-*.dist-info")  # a working pip that says it is older
        version = record.name.removeprefix("pip-").removesuffix(".dist-info")
        for file in (record / "METADATA", record / "RECORD", packages / "pip" / "__init__.py"):
            file.write_text(file.read_text().replace(version, "20.0"))
        record.rename(packages / "pip-20.0.dist-info")
        shutil.rmtree(project / ".venv" / BIN)
    outside = tmp_path / "outside" / place.name
    outside.parent.mkdir()
    place.rename(outside)
    place.symlink_to(outside)
    before = {p: p.read_bytes() for p in outside.parent.rglob("*") if p.is_file()}
    result = start(project)
    assert {p: p.read_bytes() for p in outside.parent.rglob("*") if p.is_file()} == before
    if part == "library":
        assert result.code == 0, result.output
    else:
        assert result.code != 0 and "did not change" in result.output, result.output


@pytest.mark.parametrize("linked", ["the environment", "a folder inside it"])
def test_a_link_does_not_stop_the_repair_of_pip(project, tmp_path, linked):
    ask_for_an_installation(project)
    damage_pip(project, "a part is missing")
    if linked == "the environment":
        place, target = project / ".venv", tmp_path / "environment"
    else:
        place, target = site_packages(project), project / ".venv" / "packages"
    place.rename(target)
    place.symlink_to(target)
    result = start(project)
    assert result.code == 0 and Path(result.prefix).samefile(project / ".venv"), result.output
    assert place.is_symlink()


@pytest.mark.parametrize("made_again", [True, False])
def test_packages_are_installed_for_the_python_that_runs_the_app(project, made_again):
    # The environment's Python is another one now, or the packages were deleted.
    wheel = require_a_package(project)
    assert start(project).code == 0
    site_packages(project).rename(project / ".venv" / "packages of another Python")
    if made_again:
        shutil.rmtree(project / ".venv" / BIN)
    wheel.rename(project / "away")
    assert start(project).code != 0, "the app needs the package"
    (project / "away").rename(wheel)
    for _ in range(2):
        result = start(project)
        assert result.code == 0, result.output


@pytest.mark.parametrize(
    "lost",
    [
        "nothing",
        "the commands",
        "the configuration",
        "pip",
        "compiled files",
        "nothing, but one was added",
    ],
)
def test_installed_packages_are_not_installed_again(project, lost):
    came_with_pip = site_packages(project) / "setuptools-65.5.0.dist-info"  # up to Python 3.11
    came_with_pip.mkdir(exist_ok=True)
    (came_with_pip / "METADATA").write_text("Name: setuptools\nVersion: 65.5.0\n")
    command = "[console_scripts]\nneeded-tool = needed:version\n"
    wheel = require_a_package(project, files={"needed-1.0.dist-info/entry_points.txt": command})
    assert start(project).code == 0
    wheel.unlink()  # another installation would fail
    if lost == "the commands":
        shutil.rmtree(project / ".venv" / BIN)
    elif lost == "the configuration":
        (project / ".venv" / "pyvenv.cfg").unlink()
    elif lost == "pip":
        for part in [*site_packages(project).glob("pip*"), came_with_pip]:
            shutil.rmtree(part)
    elif lost == "compiled files":
        shutil.rmtree(site_packages(project) / "needed" / "__pycache__")
    elif lost == "nothing, but one was added":
        (site_packages(project) / "added-1.0.dist-info").mkdir()
    result = start(project)
    assert result.code == 0 and result.output == "", "pip was asked: " + result.output


@pytest.mark.parametrize(
    "lost", ["one package", "packages of another folder", "PYTHONPATH", "the note"]
)
def test_what_is_lost_is_installed_again(project, tmp_path, lost):
    wheel = require_a_package(project)
    (project / "requirements.txt").write_text("needed\n")
    find = {"PIP_NO_INDEX": "1", "PIP_FIND_LINKS": str(wheel.parent)}
    assert start(project, variables=find).code == 0
    packages = site_packages(project)
    if lost == "the note":
        (project / ".venv" / ".deps-installed").write_bytes(b"\xff\x00")
    elif lost == "one package":
        for part in packages.glob("needed*"):
            shutil.rmtree(part)
    else:  # the environment found it elsewhere, as with --system-site-packages
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        for part in packages.glob("needed*"):
            part.rename(elsewhere / part.name)
        ask_for_an_installation(project)
        if lost == "PYTHONPATH":
            assert start(project, variables={**find, "PYTHONPATH": str(elsewhere)}).code == 0
        else:
            (packages / "elsewhere.pth").write_text(f"{elsewhere}\n")
            assert start(project).code == 0
            (packages / "elsewhere.pth").unlink()
    result = start(project, variables=find)
    assert result.code == 0, result.output


def test_changed_requirements_are_installed_whatever_their_date(project):
    require_a_package(project)
    assert start(project).code == 0
    (note,) = (project / ".venv").rglob(".deps-installed")
    before = note.read_bytes()
    require_a_package(project, "another")
    note.write_bytes(before)
    os.utime(project / "requirements.txt", (1e9, 1e9))  # as unpacked from an archive
    result = start(project)
    assert result.code == 0, result.output


@pytest.mark.parametrize(
    "shared, needs",
    [
        ("packages", ("another", "1.0")),
        ("environment", ("another", "1.0")),
        ("environment", ("needed", "2.0")),  # pip cannot replace a version in linked packages
    ],
)
def test_projects_that_share_get_the_requirements_of_each(project, tmp_path, shared, needs):
    other = tmp_path / "other"
    shutil.copytree(project, other, symlinks=True)
    common = tmp_path / "common"
    for each, (name, version) in ((project, ("needed", "1.0")), (other, needs)):
        require_a_package(each, name, version)
        os.utime(each / "requirements.txt", (1e9, 1e9))  # both were there before any installation
        place = site_packages(each) if shared == "packages" else each / ".venv"
        shutil.rmtree(place) if common.exists() else place.rename(common)
        place.symlink_to(common)
    for each in (project, other, other, project):
        result = start(each)
        assert result.code == 0, result.output


@pytest.mark.parametrize("other", ["of another project", "that is optional"])
def test_only_the_packages_that_pysort_needs_count(project, other):
    """Without the network, a package that PySort does not need can come and go."""
    needs = ["extra; extra == 'more'", "never; python_version < '3'"]
    wheel = require_a_package(project, needs=needs if other == "that is optional" else ())
    extra = make_a_package(project, "extra")
    python = project / ".venv" / BIN / f"python{EXE}"
    subprocess.check_call([python, "-Im", "pip", "install", "-q", str(extra)], env=clean())
    assert start(project).code == 0
    for part in site_packages(project).glob("extra*"):
        shutil.rmtree(part)
    wheel.unlink()
    extra.unlink()
    for _ in range(2):
        result = start(project)
        assert result.code == 0 and result.output == "", "pip was asked: " + result.output


@pytest.mark.parametrize("setting", ["PIP_DRY_RUN", "PIP_TARGET"])
@pytest.mark.parametrize("there", ["no version", "an older version"])
def test_a_setting_of_pip_is_not_taken_for_an_installation(project, tmp_path, setting, there):
    if there == "an older version":
        require_a_package(project)
        assert start(project).code == 0
        (project / "ran.txt").unlink()
    require_a_package(project, version="2.0")
    value = {"PIP_DRY_RUN": "1", "PIP_TARGET": str(tmp_path / "target")}[setting]
    result = start(project, variables={setting: value})
    assert result.code != 0 and result.version is None and setting in result.output, result.output
    assert "needed==2.0" in result.output and "Traceback" not in result.output
    for _ in range(2):
        result = start(project)
        assert result.code == 0, result.output


@pytest.mark.parametrize("package", ["needed", "deeper"])
def test_lost_files_are_restored_or_explained(project, package):
    """pip takes a package with a record for installed, whatever became of its files."""
    code = {"needed/__init__.py": "import deeper\nversion = '1.0'\n"}
    wheel = require_a_package(project, needs=["deeper>=1; extra == 'more'"], files=code)
    deeper = make_a_package(project, "deeper", needs=["needed"])
    (project / "requirements.txt").write_text("needed[more]>=1  # by name\n")
    find = {"PIP_NO_INDEX": "1", "PIP_FIND_LINKS": str(project)}
    assert start(project, variables=find).code == 0
    shutil.rmtree(site_packages(project) / package)
    away = [file.rename(file.with_suffix(".away")) for file in (wheel, deeper)]
    for _ in range(2):
        result = start(project, variables=find)
        last = result.output[-1500:]
        assert result.code != 0 and f"{package}==1.0" in last and "--force-reinstall" in last
    for file in away:
        file.rename(file.with_suffix(".whl"))
    for _ in range(2):
        result = start(project, variables=find)
        assert result.code == 0, result.output


@pytest.mark.parametrize("linked", ["nothing", "needed", "deeper"])
def test_the_app_starts_without_a_file_that_it_can_do_without(project, tmp_path, linked):
    """The file cannot be restored: there is no network, or it is not PySort's to change."""
    wheel = require_a_package(project, files={"needed/names.txt": "a"}, needs=["deeper"])
    make_a_package(project, "deeper")
    find = {"PIP_NO_INDEX": "1", "PIP_FIND_LINKS": str(project)}
    assert start(project, variables=find).code == 0
    names = site_packages(project) / "needed" / "names.txt"
    names.unlink()
    if linked == "nothing":
        wheel.rename(project / "away")
        package = names.parent
    else:
        package = site_packages(project) / linked
        package.rename(tmp_path / "outside")
        package.symlink_to(tmp_path / "outside")
        with (package / "__init__.py").open("a") as code:
            code.write("mine = True\n")  # the next installation would lose this line
    before = everything(package.resolve())
    for _ in range(2):
        result = start(project, variables=find)
        assert result.code == 0 and everything(package.resolve()) == before, result.output
    if linked == "nothing":
        (project / "away").rename(wheel)
        assert start(project, variables=find).code == 0 and names.exists()


def test_a_package_that_lost_part_of_its_record_is_installed_again(project):
    require_a_package(project)
    assert start(project).code == 0
    next(site_packages(project).glob("needed-*/METADATA")).unlink()
    for _ in range(2):
        result = start(project)
        assert result.code == 0, result.output


def test_requirements_that_only_pip_can_read_are_still_installed_when_lost(project):
    require_a_package(project)
    (project / "requirements.txt").rename(project / "more.txt")
    (project / "requirements.txt").write_text("-r more.txt\n")
    assert start(project).code == 0
    for part in site_packages(project).glob("needed*"):
        shutil.rmtree(part)
    for _ in range(2):
        result = start(project)
        assert result.code == 0, result.output


def test_a_start_ends_with_the_code_of_the_app(project):
    (project / "main.py").write_text("raise SystemExit(7)\n")
    result = start(project)
    assert result.code == 7 and result.output == "", result.output


def test_an_older_version_that_pip_leaves_in_linked_packages_does_not_count(project, tmp_path):
    packages = site_packages(project)
    packages.rename(tmp_path / "common")
    packages.symlink_to(tmp_path / "common")
    for version in ("1.0", "2.0", "2.0"):
        require_a_package(project, version=version)
        result = start(project)
        assert result.code == 0, result.output
    assert len(list(packages.glob("needed-*"))) == 2, "pip removed the older version"


def test_a_start_without_requirements_installs_nothing(project):
    ask_for_an_installation(project)
    (project / "requirements.txt").unlink()
    assert start(project).code == 0


@pytest.mark.parametrize("left", ["an empty folder", "no commands"])
def test_a_linked_environment_is_made_again(project, tmp_path, left):
    """venv itself does not accept a link."""
    require_a_package(project)
    (project / ".venv").rename(tmp_path / "environment")
    (project / ".venv").symlink_to(tmp_path / "environment")
    shutil.rmtree(tmp_path / "environment" / BIN)
    if left == "an empty folder":
        shutil.rmtree(tmp_path / "environment")
        (tmp_path / "environment").mkdir()
    result = start(project)
    assert result.code == 0 and Path(result.prefix).samefile(
        tmp_path / "environment"
    ), result.output
    assert (project / ".venv").is_symlink()


def test_a_first_start_shows_what_python_says_is_missing(project, tmp_path):
    # Debian and Ubuntu name the package to install, but only when venv is asked for pip.
    (tmp_path / "venv.py").write_text(
        "import sys\nsys.exit('--without-pip' not in sys.argv and 'install python3-venv')\n"
    )
    shutil.rmtree(project / ".venv")
    result = start(project, variables={"PYTHONPATH": str(tmp_path)})
    assert result.code != 0 and "install python3-venv" in result.output, result.output


@pytest.mark.parametrize("shared", ["packages", "environment", "volume"])
def test_what_is_shared_and_cannot_be_written_is_used(project, shared):
    require_a_package(project)
    assert start(project).code == 0
    ask_for_an_installation(project)
    (project / "requirements.txt").write_text("needed\n")
    place = site_packages(project) if shared == "packages" else project / ".venv"
    common = place.rename(project / "common")
    place.symlink_to(common)
    common.chmod(0o500)
    try:
        for _ in range(2):
            result = start(project, first=READ_ONLY if shared == "volume" else "")
            assert result.code == 0, result.output
    finally:
        common.chmod(0o700)


def test_an_installation_leaves_only_what_pip_installs_in_shared_packages(project, tmp_path):
    require_a_package(project)
    packages = site_packages(project)
    common = packages.rename(tmp_path / "common")
    packages.symlink_to(common)
    before = {path.name for path in common.iterdir()}
    assert start(project).code == 0
    added = {path.name for path in common.iterdir()} - before - {"__pycache__"}
    assert added == {"needed", "needed-1.0.dist-info"}


def test_the_note_does_not_replace_what_a_link_leads_to(project, tmp_path):
    ask_for_an_installation(project)
    mine = tmp_path / "mine.txt"
    mine.write_text("mine")
    (project / ".venv" / ".deps-installed").symlink_to(mine)
    assert start(project).code == 0 and mine.read_text() == "mine"


@pytest.mark.parametrize("state", ["no commands", "no configuration", "other requirements"])
@pytest.mark.parametrize("linked", ["library", "packages", "one package"])
def test_a_repair_does_not_install_outside(project, state, linked):
    """In a working environment pip installs where the link leads. That is what it is for."""
    (note,) = (project / ".venv").rglob(".deps-installed")
    before = note.read_bytes()
    require_a_package(project)
    if state == "other requirements":  # there is a note, but not about these
        note.write_bytes(before)
    packages = site_packages(project)
    (packages / "needed").mkdir()
    (packages / "needed" / "__init__.py").write_text("mine = True\n")
    place = {
        "library": packages.parents[0 if os.name == "nt" else 1],
        "packages": packages,
        "one package": packages / "needed",
    }[linked]
    outside = project / ".venv-outside"  # the name begins like the environment's
    place.rename(outside)
    place.symlink_to(outside)
    if state == "no configuration":
        (project / ".venv" / "pyvenv.cfg").unlink()
    else:
        shutil.rmtree(project / ".venv" / BIN)
    before = {p: p.read_bytes() for p in outside.rglob("*") if p.is_file()}
    for _ in range(2):  # the first start must not make the second one possible
        result = start(project)
        assert {p: p.read_bytes() for p in outside.rglob("*") if p.is_file()} == before
        assert result.code != 0 and "did not change" in result.output, result.output
        assert "Traceback" not in result.output


@pytest.mark.parametrize("written", ["a package", "a command", "a file of pip", "data"])
def test_a_repair_of_pip_does_not_install_outside(project, tmp_path, written):
    """pip writes more than packages, and it follows a link to a file that is not there yet."""
    info, outside = "needed-1.0.dist-info", tmp_path / "outside"
    files = {
        f"{info}/entry_points.txt": "[console_scripts]\nneeded-tool = needed:version\n",
        "needed-1.0.data/data/share/needed/needed.txt": "from the package",
    }
    require_a_package(project, files=files)
    damage_pip(project, "a part is missing")
    outside.mkdir()
    place, target = {
        "a package": (site_packages(project) / "needed", outside),
        "a command": (project / ".venv" / BIN / f"needed-tool{EXE}", outside / "tool"),
        "a file of pip": (project / ".venv" / BIN / f"pip{EXE}", outside / "pip"),
        "data": (project / ".venv" / "share" / "needed", outside),
    }[written]
    place.parent.mkdir(exist_ok=True)
    place.unlink(missing_ok=True)
    place.symlink_to(target)
    if target == outside:
        (outside / "__init__.py").write_text("mine = True\n")
        (outside / "needed.txt").write_text("mine")
    before = everything(outside)
    for _ in range(2):
        result = start(project)
        assert everything(outside) == before
        assert result.code != 0 and str(place) in result.output, result.output
        assert "did not change" in result.output and "Traceback" not in result.output


@pytest.mark.parametrize("linked", [True, False])
def test_making_the_environment_again_keeps_an_ignore_file(project, tmp_path, linked):
    """venv writes one from Python 3.13 on."""
    python = newer_python()
    if python is None:
        pytest.skip("there is no Python 3.13 or newer here")
    ignore = project / ".venv" / ".gitignore"
    ignore.unlink(missing_ok=True)
    mine = tmp_path / "ignore" if linked else ignore
    mine.write_text("mine\n")
    if linked:
        ignore.symlink_to(mine)
    for _ in range(2):
        shutil.rmtree(project / ".venv" / BIN)
        result = start(project, python=python)
        assert result.code == 0 and mine.read_text() == "mine\n", result.output


@pytest.mark.parametrize("folder", ["include", "library"])
def test_making_the_environment_again_makes_no_folder_outside(project, tmp_path, folder):
    environment = project / ".venv"
    if folder == "include":
        shutil.rmtree(environment / "include", ignore_errors=True)
        (environment / "include").symlink_to(tmp_path / "outside")
        (tmp_path / "outside").mkdir()
    else:  # it is there, but for another Python
        library = site_packages(project).parents[0 if os.name == "nt" else 1]
        site_packages(project).rename(library / "packages of another Python")
        library.rename(tmp_path / "outside")
        library.symlink_to(tmp_path / "outside")
    shutil.rmtree(environment / BIN)
    before = everything(tmp_path / "outside")
    result = start(project)
    assert everything(tmp_path / "outside") == before
    assert result.code == 0 or "did not change" in result.output, result.output


@pytest.mark.parametrize("target", ["outside", "inside"])
def test_a_link_that_venv_does_not_accept_is_explained(project, tmp_path, target):
    packages = site_packages(project)
    place = (tmp_path if target == "outside" else project / ".venv") / "kept"
    packages.rename(place)
    packages.symlink_to(place)
    shutil.rmtree(project / ".venv" / BIN)  # nothing is to be installed, but venv is needed
    result = start(project)
    assert result.code != 0 and "emove the" in result.output, result.output
    assert "Traceback" not in result.output
    assert ("did not change" in result.output) == (target == "outside"), result.output


def test_a_python_that_is_gone_is_replaced(project):
    """An upgrade can remove the Python that the environment was made from."""
    require_a_package(project)
    for python in (project / ".venv" / BIN).glob("python*"):
        python.unlink()
    (project / ".venv" / BIN / f"python{EXE}").symlink_to(project / "gone" / "python3")
    for _ in range(2):
        result = start(project)
        assert result.code == 0 and result.version == sys.version_info[:2], result.output


def test_a_linked_pip_is_not_used_for_a_repair(project, tmp_path):
    """It works, but it can be told to change itself."""
    require_a_package(project)
    pip = site_packages(project) / "pip"
    pip.rename(tmp_path / "pip")
    pip.symlink_to(tmp_path / "pip")
    shutil.rmtree(project / ".venv" / BIN)
    before = everything(tmp_path / "pip")
    result = start(project)
    assert result.code == 0 and not pip.is_symlink(), result.output
    assert everything(tmp_path / "pip") == before


@pytest.mark.parametrize("kind", ["pretended", "real"])
def test_an_older_python_can_start_an_environment_that_works(project, kind):
    """The environment's Python runs the app. Only making an environment needs a recent one."""
    old = {"first": OLD} if kind == "pretended" else {"python": older_python()}
    if None in old.values():
        pytest.skip("there is no older Python here")
    require_a_package(project)
    for _ in range(2):
        result = start(project, **old)
        assert result.code == 0 and result.version == sys.version_info[:2], result.output
    shutil.rmtree(project / ".venv" / BIN)
    result = start(project, **old)
    assert result.code != 0 and "3.10" in result.output and "Traceback" not in result.output
    assert not (project / ".venv" / BIN).exists()


def test_the_folder_can_have_a_name_that_the_locale_cannot_write(project):
    project = project.rename(project.with_name("\u65e5\u672c"))
    result = start(project, variables={"LC_ALL": "en_US.ISO8859-1", "PYTHONUTF8": "0"})
    assert result.code == 0 and Path(result.prefix).samefile(project / ".venv"), result.output


@pytest.mark.skipif(os.name == "nt", reason="a shell script")
def test_the_shell_script_starts_the_app_in_the_same_way(project):
    shutil.copy(SCRIPT.with_name("run.sh"), project / "scripts" / "run.sh")
    shutil.rmtree(project / ".venv")  # the commands of a copy still lead to the original
    require_a_package(project)
    assert start(project).code == 0
    site_packages(project).rename(project / ".venv" / "packages of another Python")
    (project / "ran.txt").unlink()
    done = subprocess.run(
        ["bash", str(project / "scripts" / "run.sh")],
        env=clean({"PYTHON": sys.executable}),
        capture_output=True,
        text=True,
        timeout=100,
    )
    assert done.returncode == 0 and (project / "ran.txt").exists(), done.stdout + done.stderr


def test_an_environment_that_lost_its_configuration_is_restored(project):
    # Without this file the environment's Python is the one it was made from, outside the project.
    (project / ".venv" / "pyvenv.cfg").unlink()
    mine = project / ".venv" / "notes.txt"
    mine.write_text("mine")
    result = start(project)
    assert result.code == 0 and Path(result.prefix).samefile(project / ".venv"), result.output
    assert mine.read_text() == "mine"


def test_an_old_environment_is_not_used_and_loses_nothing(project):
    """How the start goes on is open. Running the app on it or removing files is not."""
    (site_packages(project) / "sitecustomize.py").write_text(OLD)
    config = project / ".venv" / "pyvenv.cfg"
    config.write_text(
        "".join(
            "version = 3.9.6\n" if line.startswith("version") else line
            for line in config.read_text().splitlines(keepends=True)
        )
    )
    (project / ".venv" / "notes.txt").write_text("not made by the script")
    before = contents(project / ".venv")
    for _ in range(2):  # the second start must not be fooled by the first
        result = start(project)
        assert result.version is None or result.version >= (3, 10), "the app ran on an old Python"
        assert result.code == 0 or ("3.10" in result.output and "Traceback" not in result.output)
        after = contents(project)
        assert all(after.count(item) >= before.count(item) for item in before), "files were lost"
