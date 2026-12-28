from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from collections.abc import Iterable
from contextlib import suppress
from importlib import metadata
from pathlib import Path

OLDEST_PYTHON = (3, 10)
NOTE = ".deps-installed"
PYTHON_NAME = re.compile(r"(python|pypy)w?[\d.]*[dt]?(\.exe)?")

# Runs in the environment. Follows the requirements through the packages that are there: which
# ones PySort needs, and which of them are not there or have another version. The last answer
# is whether it could read every line. An option, or a path without a version, is for pip only.
FOLLOW = """
import importlib.metadata, json, pathlib, sys
from pip._vendor.packaging.requirements import InvalidRequirement, Requirement
from pip._vendor.packaging.utils import canonicalize_name

def read(line):
    line = line.split(" #")[0].strip()
    if line.endswith(".whl"):
        line = "==".join(pathlib.PurePath(line).name.split("-")[:2])
    try:
        return [Requirement(line)]
    except InvalidRequirement:
        return []

there = {}
for found in importlib.metadata.distributions():
    if found.metadata and found.metadata["Name"]:
        there.setdefault(canonicalize_name(found.metadata["Name"]), []).append(found)
lines = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
lines = [line for line in lines if line.strip() and not line.strip().startswith("#")]
todo = [(want, {""}) for line in lines for want in read(line)]
readable = len(todo) == len(lines)
needed, missing, seen = [], [], set()
while todo:
    want, extras = todo.pop()
    if want.marker and not any(want.marker.evaluate({"extra": extra}) for extra in extras):
        continue
    name = canonicalize_name(want.name)
    fits = [
        found
        for found in there.get(name, [])  # pip leaves an old version in linked packages
        if want.specifier.contains(found.version, prereleases=True)
    ]
    if not fits:
        missing.append(str(want))
    elif (name, *sorted(want.extras)) not in seen:
        seen.add((name, *sorted(want.extras)))
        needed.append(fits[0].metadata["Name"] + "==" + fits[0].version)
        for line in fits[0].requires or []:
            todo += [(each, want.extras or {""}) for each in read(line)]
print(json.dumps([sorted(set(needed)), missing, readable]))
"""


def _venv_python(venv_dir: Path) -> Path:
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _is_recent_enough(python: Path) -> bool:
    """Ask the interpreter itself. ``pyvenv.cfg`` can name a version that is not there."""
    check = f"import sys; sys.exit(sys.version_info[:2] < {OLDEST_PYTHON})"
    return subprocess.call([str(python), "-c", check]) == 0


def _is_environment(venv_dir: Path) -> bool:
    """Without ``pyvenv.cfg`` its Python is the one it was made from, outside the project."""
    check = "import os, sys; sys.exit(not os.path.samefile(sys.prefix, sys.argv[1]))"
    return subprocess.call([str(_venv_python(venv_dir)), "-Ic", check, str(venv_dir)]) == 0


def _can_install(python: Path) -> bool:
    """Install an empty list. pip can tell its version even when it cannot install.

    Nothing from outside counts: a setting or ``PYTHONPATH`` can stop a pip that is not broken.
    """
    command = [str(python), "-IB", "-m", "pip", "--isolated", "install", "--no-index"]
    command += ["--disable-pip-version-check", "-r", os.devnull]
    no_settings = {**os.environ, "PIP_CONFIG_FILE": os.devnull}
    return subprocess.run(command, env=no_settings, capture_output=True).returncode == 0


def _folders(venv_dir: Path) -> tuple[Path, list[str]]:
    """Ask the environment's Python where it installs packages, and where it looks for them."""
    ask = (
        "import json, os, sys, sysconfig\n"
        "folder = os.path.relpath(sysconfig.get_path('purelib'), sys.prefix)\n"
        "print(json.dumps([folder, sys.path]))"
    )
    folder, search = json.loads(
        subprocess.check_output([str(_venv_python(venv_dir)), "-Ic", ask], text=True)
    )
    return venv_dir / folder, search


def _incomplete(needed: Iterable[str], folders: list[str]) -> list[str]:
    """Which of these packages are not there, or lack a file that their record names.

    What lies beside the packages, such as commands, does not count, and neither do compiled
    files. The package works without them.
    """
    complete = set()
    for found in metadata.distributions(path=folders):
        if not found.metadata:  # an interrupted installation left an empty folder
            continue
        record = csv.reader((found.read_text("RECORD") or "").splitlines())
        files = [row[0] for row in record if row]
        if all(
            Path(str(found.locate_file(file))).exists()
            for file in files
            if not file.startswith("..") and not file.endswith(".pyc")
        ):
            complete.add(f"{found.metadata['Name']}=={found.version}")
    return [each for each in needed if each not in complete]


def _is_installed(note: Path, requirements: Path, folders: list[str]) -> bool:
    """The note says for which requirements pip ran, and which packages they need."""
    if not requirements.exists() or not note.exists():
        return not requirements.exists()
    wanted, *needed = note.read_text(encoding="utf-8", errors="replace").split("\n")
    return wanted == _digest(requirements) and not _incomplete(filter(None, needed), folders)


def _digest(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def _way_out(venv_dir: Path, places: Iterable[Path]) -> Path | None:
    """The first place that a link leads out of the environment. That is not PySort's to change."""
    inside = venv_dir.resolve()
    for place in places:
        target = place.resolve()
        if inside not in (target, *target.parents):
            return place
    return None


def _refuse_outside(venv_dir: Path, places: Iterable[Path]) -> None:
    place = _way_out(venv_dir, places)
    if place is not None:
        raise SystemExit(
            f"{place} leads out of {venv_dir}, and the environment does not work. PySort did "
            "not change it.\nRepair it, or rename or remove the environment, then start "
            "PySort again."
        )


def _pip_files(packages: Path) -> list[Path]:
    return [packages / "pip", *packages.glob("pip-*.dist-info")]


def _all_places(venv_dir: Path, replaced: list[Path]) -> Iterable[Path]:
    """Where an installation can write. Only pip knows the files, so this is every place.

    Not the links to the Python itself, not the note, and not what is ``replaced``: PySort
    removes those links and does not write through them.
    """
    replaced = [venv_dir / NOTE, *replaced]
    commands = _venv_python(venv_dir).parent
    for place in venv_dir.rglob("*"):
        is_python = place.parent == commands and PYTHON_NAME.fullmatch(place.resolve().name)
        if not is_python and not any(each in (place, *place.parents) for each in replaced):
            yield place


def _make_environment(venv_dir: Path, requirements: Path) -> None:
    """Make the environment, or what it lacks. What is in it stays."""
    command = [sys.executable, "-m", "venv"]
    if venv_dir.exists():
        command.append("--without-pip")  # venv would install its own over an older one
        if sys.version_info >= (3, 13):
            command.append("--without-scm-ignore-files")  # it can be the user's file
        scheme = "nt" if sys.platform == "win32" else "posix_prefix"
        packages = Path(sysconfig.get_path("purelib", scheme, {"base": str(venv_dir)}))
        if _is_installed(venv_dir / NOTE, requirements, [str(packages)]):
            _refuse_outside(venv_dir, _made_by_venv(command, venv_dir))
        else:  # pip follows
            _refuse_outside(venv_dir, _all_places(venv_dir, _pip_files(packages)))
        for python in _venv_python(venv_dir).parent.glob("python*"):
            if not python.exists():  # it leads to a Python that is gone, and venv would keep it
                python.unlink()
    subprocess.check_call([*command, str(venv_dir.resolve())])  # venv does not accept a link


def _made_by_venv(command: list[str], venv_dir: Path) -> list[Path]:
    """What venv writes depends on the Python, so let it make another environment and look."""
    with tempfile.TemporaryDirectory() as folder:
        subprocess.check_call([*command, folder])
        made = [
            venv_dir / place.relative_to(folder)
            for place in Path(folder).rglob("*")
            if not place.is_symlink() and not (place.is_dir() and any(place.iterdir()))
        ]
    return [place for place in made if place.is_symlink() or not place.is_dir()]


def _replace_pip(python: Path, packages: Path) -> None:
    """Replace this pip only, with its record. ensurepip keeps a pip that has one."""
    for part in _pip_files(packages):
        if part.is_symlink():
            part.unlink()  # what it leads to stays
        elif part.exists():
            shutil.rmtree(part)
    subprocess.check_call([str(python), "-Im", "ensurepip", "--default-pip"])


def _install(venv_dir: Path, requirements: Path, made: bool) -> str:
    """Install what PySort needs. The answer is empty, or says what may be wrong.

    pip can succeed without installing anything: after a dry run, or when a package has some of
    its record but not its files. So look at what is there afterwards.
    """
    python, note = _venv_python(venv_dir), venv_dir / NOTE
    packages, folders = _folders(venv_dir)
    if _is_installed(note, requirements, folders):
        return ""
    works = _can_install(python)
    if made or not works:
        _refuse_outside(venv_dir, _all_places(venv_dir, _pip_files(packages)))
        if not works or _way_out(venv_dir, _all_places(venv_dir, [])) is not None:
            _replace_pip(python, packages)  # none yet, broken, or not in the environment

    # -I: what PYTHONPATH adds is not installed.
    pip = [str(python), "-Im", "pip", "install", "--disable-pip-version-check"]
    pip += ["-r", str(requirements)]
    follow = [str(python), "-Ic", FOLLOW, str(requirements)]
    done = subprocess.call(pip) == 0
    needed, missing, readable = json.loads(subprocess.check_output(follow, text=True))
    wrong, outside = missing + _incomplete(needed, folders), None
    if done and wrong:
        outside = _way_out(venv_dir, _all_places(venv_dir, []))
        if outside is None:
            done = subprocess.call([*pip, "--force-reinstall"]) == 0
            needed, missing, readable = json.loads(subprocess.check_output(follow, text=True))
            wrong = missing + _incomplete(needed, folders)
    if done and not wrong:
        if not readable:
            return ""  # only pip knows what these lines need, so the next start asks it again
        with suppress(OSError):  # a read-only environment: the next start asks pip again
            note.unlink(missing_ok=True)  # it can be a link
            note.write_text("\n".join([_digest(requirements), *needed]), encoding="utf-8")
        return ""
    advice = (
        f"pip did not install all that PySort needs in {venv_dir}.\n"
        f"Missing or incomplete: {', '.join(wrong) or 'not known'}\n"
        + (f"PySort did not replace files, because {outside} leads out of it.\n" if outside else "")
        + "Check the network and the settings of pip, such as PIP_DRY_RUN and PIP_TARGET. Then "
        f'start PySort again, or run:\n"{python}" -m pip install --force-reinstall -r '
        f'"{requirements}"\n'
        "If that fails too, rename or remove the environment and start PySort again."
    )
    if missing:
        raise SystemExit(advice)
    return advice  # the app may still work, for example without the network


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    venv_dir = project_root / ".venv"
    requirements = project_root / "requirements.txt"

    venv_python = _venv_python(venv_dir)
    if venv_python.exists() and not _is_recent_enough(venv_python):
        raise SystemExit(
            f"The Python in {venv_dir} is older than 3.10, or it does not run. PySort did not "
            "change that folder.\nRename or remove it, then start PySort again."
        )
    make = not venv_python.exists() or not _is_environment(venv_dir)
    if make:
        if sys.version_info[:2] < OLDEST_PYTHON:
            raise SystemExit("PySort needs Python 3.10 or newer.")
        _make_environment(venv_dir, requirements)
    if not venv_python.exists():
        raise SystemExit("Virtual environment missing python interpreter.")
    advice = _install(venv_dir, requirements, make)

    env = os.environ.copy()
    src_path = str(project_root / "src")
    if env.get("PYTHONPATH"):
        env["PYTHONPATH"] = src_path + os.pathsep + env["PYTHONPATH"]
    else:
        env["PYTHONPATH"] = src_path
    code = subprocess.call([str(venv_python), str(project_root / "main.py")], env=env)
    if code:
        raise SystemExit(advice or code)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(
            f"PySort could not prepare its environment: {error}\n"
            "Rename or remove the .venv folder, then start PySort again."
        ) from None
