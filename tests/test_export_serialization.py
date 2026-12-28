from __future__ import annotations

import json
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication

from app.algos.registry import INFO, REGISTRY, load_all_algorithms
from app.core.base import AlgorithmVisualizerBase, VizConfig
from app.core.benchmark import Measurement
from app.core.replay import apply_step_sequence
from app.core.step import Step

VisualizerBundle = tuple[AlgorithmVisualizerBase, list[int], list[Step]]


@pytest.fixture
def bubble_visualizer(qapp: QApplication) -> VisualizerBundle:  # noqa: F811 - shared fixture
    load_all_algorithms()
    info = INFO["Bubble Sort"]
    visualizer = AlgorithmVisualizerBase(info, REGISTRY[info.name], VizConfig())

    original = [5, 3, 1, 4]
    visualizer._initial_array = list(original)

    working = list(original)
    steps = list(REGISTRY[info.name](working))

    visualizer._array = working
    visualizer._steps = steps
    visualizer._checkpoints = [(0, list(original), 0, 0, 0)]
    visualizer._current_preset = "random"
    visualizer._current_seed = 99

    return visualizer, original, steps


def test_export_json_roundtrip(bubble_visualizer: VisualizerBundle, tmp_path: Path) -> None:
    visualizer, original, steps = bubble_visualizer
    export_path = tmp_path / "session.json"

    visualizer._export_json(str(export_path))

    assert export_path.exists()

    data = json.loads(export_path.read_text(encoding="utf-8"))
    assert data["algo"] == "Bubble Sort"
    assert data["preset"] == "random"
    assert data["seed"] == 99

    exported_steps = [
        Step(entry["op"], tuple(entry["indices"]), entry.get("payload")) for entry in data["steps"]
    ]

    restored = apply_step_sequence(original, exported_steps)
    assert restored == visualizer._array
    assert len(exported_steps) == len(steps)


def test_export_csv_creates_rows(bubble_visualizer: VisualizerBundle, tmp_path: Path) -> None:
    visualizer, _original, steps = bubble_visualizer
    export_path = tmp_path / "steps.csv"

    visualizer._export_csv(str(export_path))

    contents = export_path.read_text(encoding="utf-8").strip().splitlines()
    # header + one row per step
    assert len(contents) == len(steps) + 1
    assert contents[0].split(",")[:2] == ["idx", "op"]


def test_benchmark_dataset_returns_entries(
    bubble_visualizer: VisualizerBundle,
) -> None:
    visualizer, original, steps = bubble_visualizer

    # Populate the benchmark snapshot the way a completed run would, then exercise
    # the real row-construction API (_collect_benchmark_rows -> get_last_run_benchmark_row).
    # Distinct sentinel counts prove each metric lands under its own column.
    visualizer._benchmark_last_snapshot = {
        "dataset": list(original),
        "run": 0,
        "preset": "random",
        "seed": 101,
        "steps": len(steps),
        "comparisons": 11,
        "swaps": 7,
        "writes": 3,
        "logical_seconds": 0.0,
        "wall_seconds": 0.0,
        "sorted": True,
        "measurement": Measurement(125000, 7),
    }

    rows = visualizer._collect_benchmark_rows()
    assert rows, "Benchmark returned no rows"
    first_row = rows[0]

    header = AlgorithmVisualizerBase.BENCHMARK_COLUMNS
    # Current schema: writes must sit immediately after swaps.
    assert header.index("writes") == header.index("swaps") + 1
    assert len(first_row) == len(header)
    assert first_row[header.index("algo")] == "Bubble Sort"
    assert first_row[header.index("preset")] == "random"
    assert first_row[header.index("seed")] in ("", 101)
    assert first_row[header.index("comparisons")] == 11
    assert first_row[header.index("swaps")] == 7
    assert first_row[header.index("writes")] == 3
    assert first_row[header.index("sorted")] in (0, 1)
    assert first_row[header.index("error")] == ""
