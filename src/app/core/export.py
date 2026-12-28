"""Write a recorded run to a file. Each function works from the run it is given."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from PIL import Image

from app.core.run import CUSTOM, Run
from app.presets import get_preset

GIF_FRAMES = 120


def preset_label(key: str) -> str:
    if key == CUSTOM:
        return "Custom"
    try:
        return get_preset(key).label
    except KeyError:
        return key


def write_csv(run: Run, path: str | Path) -> None:
    with open(path, "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["idx", "op", "indices", "payload"])
        for idx, step in enumerate(run.steps):
            writer.writerow(
                [
                    idx,
                    step.op,
                    " ".join(str(i) for i in step.indices),
                    "" if step.payload is None else step.payload,
                ]
            )


def write_json(run: Run, path: str | Path, config: dict[str, Any]) -> None:
    dataset = run.dataset
    payload = {
        "algo": run.algorithm,
        "preset": dataset.preset,
        "preset_label": preset_label(dataset.preset),
        "seed": dataset.seed,
        "config": {"n": len(dataset.values), **config},
        "initial": list(dataset.values),
        "steps": [
            {
                "idx": idx,
                "op": step.op,
                "indices": list(step.indices),
                "payload": list(step.payload) if isinstance(step.payload, tuple) else step.payload,
            }
            for idx, step in enumerate(run.steps)
        ],
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)


def gif_positions(run: Run) -> Iterator[int]:
    """The positions a GIF shows: evenly spaced, and always the last one."""
    last = len(run.steps)
    yield from range(0, last, max(1, last // GIF_FRAMES))
    yield last


def write_gif(frames: Sequence[Image.Image], path: str | Path, fps: int) -> None:
    first, *rest = frames
    first.save(
        path,
        format="GIF",
        save_all=True,
        append_images=rest or [first.copy()],
        duration=max(20, int(1000 / max(1, fps))),
        loop=0,
        disposal=2,
    )
