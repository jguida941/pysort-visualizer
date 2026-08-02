"""Offscreen capture of every README asset: screenshots and the demo video.

Builds the launcher, the single-algorithm suite and the compare window with
``QT_QPA_PLATFORM=offscreen`` and grabs ``.png`` stills, then steps a handful of
sorts frame-by-frame and hands the frames to ffmpeg for ``demo.mp4`` /
``demo.gif``. Nothing here depends on window focus or an attached display, so a
capture cannot be spoiled by an overlapping window the way a screencapture(1) of
a live app can.

Every window must render: a construction or grab failure is reported and the
process exits non-zero rather than silently writing a short asset list.

Usage:
    QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/dev/capture_media.py [out_dir]

Default out_dir is ``img/`` at the repo root.
"""

from __future__ import annotations

import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QWidget

from app.algos.registry import INFO, load_all_algorithms
from app.app import LauncherWindow
from app.presets import generate_dataset
from app.ui_shared.constants import APP_DOMAIN, APP_NAME, ORG_NAME
from app.ui_shared.design_system import theme_for_settings
from app.ui_shared.professional_theme import apply_app_theme

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# Fixed seed + fixed preset => a re-run reproduces byte-comparable framing, so a
# refreshed screenshot diff shows real UI change and not a new random array.
_SEED = 20260802
_ARRAY_N = 28
_ARRAY_LO = 5
_ARRAY_HI = 100

_SUITE_SIZE = (1280, 900)
_COMPARE_SIZE = (1440, 900)
_LAUNCHER_SIZE = (1000, 700)

# Where each still is grabbed from, as a fraction of the algorithm's total run.
# Mid-run shows highlights (compare/swap/pivot bands) actually lit up; an idle
# window at step 0 is a screenshot of nothing happening.
_STILL_PROGRESS = 0.45

# One still per algorithm made the README a wall of near-identical screenshots,
# so the grid shows a representative spread instead: two O(n^2) comparison sorts,
# a divide-and-conquer, and a non-comparison sort.
_STILL_ALGOS = ("Bubble Sort", "Quick Sort", "Merge Sort", "Radix Sort LSD")

# The montage in demo.mp4 / demo.gif: two single-view sorts, then compare mode.
_VIDEO_ALGOS = ("Bubble Sort", "Quick Sort")
_VIDEO_FPS = 30
_VIDEO_MAX_FRAMES_PER_ALGO = 200
_VIDEO_COMPARE_FRAMES = 220

# GIF quality. A 256-colour GIF is unkind to small UI text, and the previous
# 760px downscale from a 1280px window was what made the demo look soft. A
# shorter montage buys back the bytes to hold 1100px, and sierra2_4a keeps
# gradients clean without the mushy edges bayer dithering gave the bar labels.
# GitHub renders a GIF inline in a README but not an .mp4, so both are produced
# from the same frames; the .mp4 stays at full window resolution.
_GIF_WIDTH = 1100
_GIF_FPS = 14
_GIF_DITHER = "sierra2_4a"

_failures: list[str] = []


def _slug(name: str) -> str:
    return name.lower().replace(" ", "-")


def _dataset() -> list[int]:
    return generate_dataset("random", _ARRAY_N, _ARRAY_LO, _ARRAY_HI, random.Random(_SEED))


def _grab(widget: QWidget, path: Path) -> None:
    # QPixmap.save reports most write failures via a False return, not an
    # exception -- treat that as a hard failure so a capture run cannot silently
    # "save" nothing (the rule scripts/dev/screenshot_wave2.py already follows).
    if not widget.grab().save(str(path)):
        raise RuntimeError(f"QPixmap.save failed for {path}")


def _settle(app: QApplication, rounds: int = 3) -> None:
    for _ in range(rounds):
        app.processEvents()


def _prime(app: QApplication, viz: object) -> None:
    """Load the fixed dataset and bind a FRESH step generator to it.

    ``_set_array`` deliberately does not touch ``_step_source``, so setting an
    array alone leaves the old generator bound to the *previous* array -- the
    canvas would then animate steps that do not describe the bars on screen.
    Clearing the input field matters too: ``_ensure_run_is_ready`` parses that
    field first and would otherwise re-load whatever text is in it instead of
    the dataset we just set.
    """
    viz.le_input.clear()
    viz._set_array(_dataset(), persist=False)  # noqa: SLF001 - the automation hook
    viz._step_source = None  # noqa: SLF001 - force a rebind, not an early return
    if not viz._ensure_run_is_ready():  # noqa: SLF001
        raise RuntimeError("visualizer refused to prime a run")
    _settle(app)


def _run_length(app: QApplication, viz: object) -> int:
    """Total steps in a full run, measured by exhausting a primed generator."""
    _prime(app, viz)
    steps = 0
    while steps < 20_000 and viz.player_step_forward():
        steps += 1
    if steps == 0:
        raise RuntimeError("primed run produced no steps")
    return steps


def _drive_to(app: QApplication, viz: object, fraction: float) -> None:
    """Step the visualizer to ``fraction`` of its run so highlights are lit."""
    total = _run_length(app, viz)
    _prime(app, viz)
    for _ in range(max(1, int(total * fraction))):
        if not viz.player_step_forward():
            break
    _settle(app)


def _capture_stills(app: QApplication, out_dir: Path) -> None:
    from app.ui_compare.window import CompareWindow
    from app.ui_single.window import SuiteWindow

    # ---- launcher ----
    launcher = LauncherWindow()
    launcher.resize(*_LAUNCHER_SIZE)
    launcher.show()
    _settle(app)
    _grab(launcher, out_dir / "launcher.png")
    launcher.hide()
    print("saved launcher.png")

    # ---- single-algorithm suite, one still per algorithm ----
    suite = SuiteWindow(on_home=lambda: None)
    suite.resize(*_SUITE_SIZE)
    suite.show()
    _settle(app)

    for key in _STILL_ALGOS:
        if key not in INFO:
            _failures.append(f"algo-{_slug(key)}: not registered")
            print(f"FAILED algo-{_slug(key)}: not registered")
            continue
        try:
            suite.select_algorithm(key)
            _settle(app)
            _drive_to(app, suite.viz, _STILL_PROGRESS)
            _grab(suite, out_dir / f"algo-{_slug(key)}.png")
            print(f"saved algo-{_slug(key)}.png")
        except Exception as exc:
            _failures.append(f"algo-{_slug(key)}: {exc!r}")
            print(f"FAILED algo-{_slug(key)}: {exc!r}")

    # The hero single-view shot reuses the default algorithm.
    try:
        suite.select_algorithm("Bubble Sort")
        _settle(app)
        _drive_to(app, suite.viz, _STILL_PROGRESS)
        _grab(suite, out_dir / "single-view.png")
        print("saved single-view.png")
    except Exception as exc:
        _failures.append(f"single-view: {exc!r}")
        print(f"FAILED single-view: {exc!r}")

    # ---- high-contrast theme, same window ----
    try:
        suite.apply_theme("high-contrast")
        _settle(app)
        _drive_to(app, suite.viz, _STILL_PROGRESS)
        _grab(suite, out_dir / "single-view-high-contrast.png")
        print("saved single-view-high-contrast.png")
        suite.apply_theme("dark")
        _settle(app)
    except Exception as exc:
        _failures.append(f"single-view-high-contrast: {exc!r}")
        print(f"FAILED single-view-high-contrast: {exc!r}")

    suite.hide()

    # ---- compare / dual view ----
    try:
        compare = CompareWindow(on_home=lambda: None)
        compare.resize(*_COMPARE_SIZE)
        compare.show()
        _settle(app)
        # prepare_dataset/controller live on the hosted CompareView, not on the
        # QMainWindow shell, which exposes only apply_theme publicly.
        view = compare._view  # noqa: SLF001
        view.prepare_dataset(_dataset())
        _settle(app)
        for _ in range(int(_ARRAY_N * 6)):
            view.controller.step_forward()
        _settle(app)
        _grab(compare, out_dir / "compare-view.png")
        print("saved compare-view.png")
        compare.hide()
    except Exception as exc:
        _failures.append(f"compare-view: {exc!r}")
        print(f"FAILED compare-view: {exc!r}")


def _capture_compare_segment(app: QApplication, frame_dir: Path, index: int) -> int:
    """Append a compare-mode segment to the montage and return the next index.

    Rendered at _SUITE_SIZE rather than _COMPARE_SIZE on purpose: every frame fed
    to ffmpeg's image2 demuxer has to share one resolution, and the single-view
    segments already fixed it.
    """
    from app.ui_compare.window import CompareWindow

    try:
        compare = CompareWindow(on_home=lambda: None)
        compare.resize(*_SUITE_SIZE)
        compare.show()
        _settle(app)
        view = compare._view  # noqa: SLF001 - see _capture_stills
        view.prepare_dataset(_dataset())
        _settle(app)

        for _ in range(_VIDEO_FPS // 2):  # opening hold
            _grab(compare, frame_dir / f"f{index:06d}.png")
            index += 1

        emitted = 0
        while emitted < _VIDEO_COMPARE_FRAMES:
            # CompareController.step_forward returns None, so unlike the single
            # view there is no completion signal to break on; the frame budget is
            # sized well under the shortest run at _ARRAY_N.
            view.controller.step_forward()
            app.processEvents()
            _grab(compare, frame_dir / f"f{index:06d}.png")
            index += 1
            emitted += 1

        for _ in range(_VIDEO_FPS):  # closing hold
            _grab(compare, frame_dir / f"f{index:06d}.png")
            index += 1
        print(f"captured compare mode: {emitted} frames")
        compare.hide()
    except Exception as exc:
        _failures.append(f"video/compare: {exc!r}")
        print(f"FAILED video/compare: {exc!r}")
    return index


def _capture_video(app: QApplication, out_dir: Path) -> None:
    from app.ui_single.window import SuiteWindow

    if shutil.which("ffmpeg") is None:
        _failures.append("video: ffmpeg not on PATH")
        print("FAILED video: ffmpeg not on PATH")
        return

    suite = SuiteWindow(on_home=lambda: None)
    suite.resize(*_SUITE_SIZE)
    suite.show()
    _settle(app)

    frame_dir = Path(tempfile.mkdtemp(prefix="pysort-frames-"))
    index = 0
    try:
        for key in _VIDEO_ALGOS:
            if key not in INFO:
                print(f"skipping {key}: not registered")
                continue
            suite.select_algorithm(key)
            _settle(app)
            _prime(app, suite.viz)

            # Hold the opening frame briefly so each algorithm reads as a
            # distinct segment rather than a hard cut mid-sort.
            for _ in range(_VIDEO_FPS // 2):
                _grab(suite, frame_dir / f"f{index:06d}.png")
                index += 1

            emitted = 0
            while emitted < _VIDEO_MAX_FRAMES_PER_ALGO:
                if not suite.viz.player_step_forward():
                    break
                app.processEvents()
                _grab(suite, frame_dir / f"f{index:06d}.png")
                index += 1
                emitted += 1

            for _ in range(_VIDEO_FPS):  # hold the sorted result
                _grab(suite, frame_dir / f"f{index:06d}.png")
                index += 1
            # A segment of pure hold frames is a video of a still image; that
            # must fail the run, not quietly ship as a "demo".
            if emitted == 0:
                _failures.append(f"video/{key}: 0 sort frames")
                print(f"FAILED video/{key}: 0 sort frames")
            else:
                print(f"captured {key}: {emitted} sort frames")

        suite.hide()
        index = _capture_compare_segment(app, frame_dir, index)

        if index == 0:
            _failures.append("video: no frames captured")
            print("FAILED video: no frames captured")
            return

        mp4 = out_dir / "demo.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-framerate", str(_VIDEO_FPS),
                "-i", str(frame_dir / "f%06d.png"),
                # yuv420p + even dimensions = the combination QuickTime and
                # every browser will actually play.
                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
                # crf 16 keeps the bar labels and sidebar text crisp; the default
                # 23 smeared them, and this is UI footage, not camera noise.
                "-c:v", "libx264", "-preset", "slow", "-crf", "16",
                "-movflags", "+faststart",
                str(mp4),
            ],
            check=True,
        )
        print(f"saved demo.mp4 ({mp4.stat().st_size // 1024} KB, {index} frames)")

        # GitHub renders a .gif inline in a README; an .mp4 committed to the
        # repo does not. Two-pass palette keeps the bar colors from banding.
        palette = frame_dir / "palette.png"
        vf = f"fps={_GIF_FPS},scale={_GIF_WIDTH}:-1:flags=lanczos"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4),
             "-vf", f"{vf},palettegen=stats_mode=diff", str(palette)],
            check=True,
        )
        gif = out_dir / "demo.gif"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-i", str(palette),
             "-lavfi", f"{vf}[x];[x][1:v]paletteuse=dither={_GIF_DITHER}", str(gif)],
            check=True,
        )
        print(f"saved demo.gif ({gif.stat().st_size // 1024} KB)")
    except subprocess.CalledProcessError as exc:
        _failures.append(f"video: ffmpeg exited {exc.returncode}")
        print(f"FAILED video: ffmpeg exited {exc.returncode}")
    finally:
        shutil.rmtree(frame_dir, ignore_errors=True)
        suite.hide()


def main() -> None:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else _REPO_ROOT / "img"
    out_dir.mkdir(parents=True, exist_ok=True)

    load_all_algorithms()

    app = QApplication(sys.argv[:1])
    app.setOrganizationDomain(APP_DOMAIN)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion("0.1.0")

    settings = QSettings(ORG_NAME, APP_NAME)
    original_theme = settings.value("ui/theme")
    settings.setValue("ui/theme", "dark")
    settings.sync()
    apply_app_theme(app, theme_for_settings("dark"))

    try:
        _capture_stills(app, out_dir)
        _capture_video(app, out_dir)
    finally:
        # Leave the developer's own theme preference exactly as it was found.
        if original_theme is None:
            settings.remove("ui/theme")
        else:
            settings.setValue("ui/theme", original_theme)
        settings.sync()

    if _failures:
        print(f"CAPTURE FAILED: {len(_failures)} asset(s) did not render: {_failures}")
        sys.exit(1)
    print(f"\nAll assets written to {out_dir}")


if __name__ == "__main__":
    main()
