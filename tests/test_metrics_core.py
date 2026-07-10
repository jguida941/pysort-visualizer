"""Tests for :mod:`app.core.metrics` (count_inversions, measure_algorithm)."""

from __future__ import annotations

import random

from app.algos.registry import REGISTRY, load_all_algorithms
from app.core.metrics import count_inversions, measure_algorithm
from app.core.step import Step
from app.presets import generate_dataset


def test_count_inversions_sorted_is_zero() -> None:
    assert count_inversions([1, 2, 3, 4, 5]) == 0
    assert count_inversions([]) == 0
    assert count_inversions([7]) == 0


def test_count_inversions_reversed_n5_is_10() -> None:
    # A strictly reversed sequence of length n has n * (n - 1) / 2 inversions.
    assert count_inversions([5, 4, 3, 2, 1]) == 10


def test_count_inversions_with_duplicates() -> None:
    # Equal elements are never counted as inversions.
    assert count_inversions([1, 1, 1]) == 0
    # [2, 2, 1, 1]: each of the two 2s precedes each of the two 1s -> 4.
    assert count_inversions([2, 2, 1, 1]) == 4


def _seeded_dataset() -> list[int]:
    """Small, deterministic dataset (n=12, values 0..20) for trace-based tests."""
    rng = random.Random(42)
    return generate_dataset("random", 12, 0, 20, rng)


def test_measure_bubble_trace_consistency() -> None:
    load_all_algorithms()
    data = _seeded_dataset()
    work = list(data)
    steps = list(REGISTRY["Bubble Sort"](work))
    metrics = measure_algorithm(steps)

    assert work == sorted(data)
    # Every step is tallied exactly once, so op_counts sums to the total.
    assert sum(metrics["op_counts"].values()) == metrics["total"]
    # The comparison / swap buckets agree with the raw op tallies.
    assert metrics["comparisons"] == metrics["op_counts"].get("compare", 0)
    assert metrics["swaps"] == metrics["op_counts"].get("swap", 0)
    # Bubble sort only swaps adjacent elements and never swaps more than it compares.
    assert metrics["non_adjacent_swaps"] == 0
    assert metrics["swaps"] <= metrics["comparisons"]


def test_measure_counting_trace_writes_include_write_op() -> None:
    load_all_algorithms()
    data = _seeded_dataset()
    work = list(data)
    steps = list(REGISTRY["Counting Sort"](work))
    metrics = measure_algorithm(steps)

    assert work == sorted(data)
    assert sum(metrics["op_counts"].values()) == metrics["total"]
    # Counting Sort emits `write` ops; the writes bucket now includes them.
    write_ops = metrics["op_counts"].get("write", 0)
    assert write_ops > 0
    assert metrics["writes"] >= write_ops
    # Counting Sort uses only `write` (no set/shift), so the bucket equals it.
    assert metrics["writes"] == write_ops
    assert metrics["writes"] > 0


def test_writes_bucket_counts_set_shift_and_write() -> None:
    # Locks the one behavior change vs. the original script: `write` counts too.
    steps = [
        Step("set", (0,), 1),
        Step("shift", (1,), 2),
        Step("write", (2,), 3),
        Step("compare", (0, 1)),
        Step("swap", (0, 4), (1, 2)),
    ]
    metrics = measure_algorithm(steps)
    assert metrics["writes"] == 3  # set + shift + write
    assert metrics["comparisons"] == 1
    assert metrics["swaps"] == 1
    assert metrics["non_adjacent_swaps"] == 1  # indices (0, 4) are not adjacent
    assert metrics["total"] == 5
    assert sum(metrics["op_counts"].values()) == 5
