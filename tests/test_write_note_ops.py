"""Tests for the ``write`` and ``note`` step ops emitted by counting sort.

Counting sort (``src/app/algos/counting.py``) emits ``write`` (array store) and
``note`` (narration-only marker) step ops. Before slice S0.1, the step consumers
(``_apply_step``, ``_narrate_step``, ``apply_step_sequence``) did not handle these
ops: ``_apply_step``'s else-branch raised ``ValueError("Unknown step op: ...")``,
so counting-sort playback and seek crashed outright.

These tests drive the real playback/seek/replay paths for counting sort to prove
the ops are handled, the reconstructed array is correct, and the writes counter is
tracked and restored across checkpoints.
"""

from __future__ import annotations

import random

import pytest
from PyQt6.QtWidgets import QApplication

from app.algos.registry import INFO, REGISTRY, load_all_algorithms
from app.core.base import AlgorithmVisualizerBase, VizConfig
from app.core.replay import apply_step_sequence
from app.core.step import Step

load_all_algorithms()

COUNTING = "Counting Sort"

# Small dataset with duplicates and negatives (counting sort offsets negatives).
# Non-fallback path -> emits only `write` + `confirm` ops.
SMALL_DATA = [3, -2, 5, -2, 0, 1, 5, -1]

# Fallback dataset: value range far exceeds the threshold, so counting sort takes
# its sorted() fallback path, which emits a leading `note` op then `write` ops.
FALLBACK_DATA = [0, 500]


def _new_viz() -> AlgorithmVisualizerBase:
    info = INFO[COUNTING]
    return AlgorithmVisualizerBase(info, REGISTRY[info.name], VizConfig())


def _counting_steps(data: list[int]) -> list[Step]:
    # Feed the generator its own copy; the visualizer reconstructs state itself.
    return list(REGISTRY[COUNTING](list(data)))


def _prime_full_playback(data: list[int]) -> tuple[AlgorithmVisualizerBase, list[Step]]:
    """Drive the *real* playback path: _set_array then _process_step per step.

    _process_step calls _narrate_step + _apply_step and lays down checkpoints at
    the configured stride, exactly as live animation does.
    """
    viz = _new_viz()
    viz._set_array(list(data), persist=False)
    steps = _counting_steps(data)
    for step in steps:
        viz._process_step(step)
    return viz, steps


def _fresh_forward(
    data: list[int], steps: list[Step], target: int
) -> tuple[list[int], int, int, int]:
    """Independent oracle: forward-apply steps[:target] on a fresh visualizer."""
    viz = _new_viz()
    viz._set_array(list(data), persist=False)
    for step in steps[:target]:
        viz._apply_step(step)
    return list(viz._array), viz._comparisons, viz._swaps, viz._writes


def test_counting_sort_full_playback_sorts_without_error(qapp: QApplication) -> None:
    viz, steps = _prime_full_playback(SMALL_DATA)

    # Sanity: we are actually exercising the `write` op.
    assert any(s.op == "write" for s in steps)
    # Playback via the real _apply_step path reconstructs the sorted array.
    assert viz._array == sorted(SMALL_DATA)
    # One write per element on the non-fallback path.
    assert viz._writes == len(SMALL_DATA)
    # Counting sort is not comparison-based: no compares/swaps recorded.
    assert viz._comparisons == 0
    assert viz._swaps == 0


def test_counting_sort_fallback_note_playback(qapp: QApplication) -> None:
    # The fallback path emits a `note` op; playback must not raise and must sort.
    viz, steps = _prime_full_playback(FALLBACK_DATA)

    assert any(s.op == "note" for s in steps)
    assert any(s.op == "write" for s in steps)
    assert viz._array == sorted(FALLBACK_DATA)
    # `note` must not mutate the array nor bump the writes counter.
    assert viz._writes == sum(s.op == "write" for s in steps)


def test_counting_sort_seek_round_trip(qapp: QApplication) -> None:
    # 150 elements -> 300 steps, which crosses the checkpoint stride (200) so the
    # seek path must restore array + metrics from a mid-run checkpoint.
    rng = random.Random(1234)
    data = [rng.randint(-40, 40) for _ in range(150)]

    viz, steps = _prime_full_playback(data)
    assert len(steps) > viz.cfg.checkpoint_stride  # a checkpoint at 200 exists

    targets = [
        0,
        1,
        viz.cfg.checkpoint_stride - 1,  # 199: just before the checkpoint
        viz.cfg.checkpoint_stride,  # 200: exactly at the checkpoint
        viz.cfg.checkpoint_stride + 1,  # 201: forces replay from the checkpoint
        len(steps) // 2,
        len(steps),
    ]
    for target in targets:
        exp_arr, exp_c, exp_s, exp_w = _fresh_forward(data, steps, target)
        viz._seek(target)
        assert viz._array == exp_arr, f"array mismatch at seek {target}"
        assert viz._comparisons == exp_c, f"comparisons mismatch at seek {target}"
        assert viz._swaps == exp_s, f"swaps mismatch at seek {target}"
        assert viz._writes == exp_w, f"writes mismatch at seek {target}"

    # Seeking to the end reproduces the fully sorted array.
    viz._seek(len(steps))
    assert viz._array == sorted(data)
    assert viz._writes == len(data)


@pytest.mark.parametrize("data", [SMALL_DATA, FALLBACK_DATA])
def test_apply_step_sequence_replay_parity(qapp: QApplication, data: list[int]) -> None:
    steps = _counting_steps(data)
    result = apply_step_sequence(list(data), steps)
    assert result == sorted(data)


def test_narrate_write_and_note(qapp: QApplication) -> None:
    viz = _new_viz()
    viz._set_array(list(SMALL_DATA), persist=False)

    # `write` narration is non-empty and mentions the value + index.
    write_narration = viz._narrate_step(Step("write", (2,), 7))
    assert write_narration
    assert "7" in write_narration
    assert "2" in write_narration

    # `note` narration returns the payload string verbatim.
    note_payload = "fallback=sorted k=501 n=2"
    assert viz._narrate_step(Step("note", (), note_payload)) == note_payload

    # A `note` with a non-string payload falls back to the empty string.
    assert viz._narrate_step(Step("note", (), None)) == ""
