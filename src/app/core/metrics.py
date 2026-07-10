"""Offline metrics for algorithm step traces.

Pure, UI-independent helpers for measuring the work a sorting algorithm
performs. They operate only on data -- integer sequences and
:class:`~app.core.step.Step` traces -- so they can be reused by the offline
verification script, tests, and any headless analysis without importing the Qt
layer.

Two metrics are provided:

``count_inversions``
    The number of out-of-order pairs ``(i, j)`` with ``i < j`` and
    ``data[i] > data[j]``. Equal elements are never counted, so a sorted (or
    all-equal) sequence has zero inversions and a strictly reversed sequence of
    length ``n`` has ``n * (n - 1) / 2``.

``measure_algorithm``
    Aggregate counters describing a step trace (comparisons, swaps, writes,
    confirms, and a per-op breakdown). See its docstring for each bucket.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import TypedDict

from app.core.step import Step


class AlgorithmMetrics(TypedDict):
    """Aggregate counters produced by :func:`measure_algorithm`.

    ``op_counts`` is a live :class:`collections.Counter`; every other field is a
    plain ``int``. See :func:`measure_algorithm` for each field's definition.
    """

    total: int
    comparisons: int
    swaps: int
    non_adjacent_swaps: int
    writes: int
    confirms: int
    op_counts: Counter[str]


def count_inversions(data: list[int]) -> int:
    """Return the inversion count of ``data`` using a mergesort accumulator.

    An *inversion* is a pair of positions ``(i, j)`` with ``i < j`` and
    ``data[i] > data[j]`` -- two elements out of order relative to ascending
    sort. Equal values are not inversions (ties keep the left run first), so the
    result equals the minimum number of adjacent swaps needed to sort the
    sequence. Runs in ``O(n log n)`` time and does not mutate ``data``.

    Examples:
        >>> count_inversions([1, 2, 3])
        0
        >>> count_inversions([3, 2, 1])
        3
    """

    def merge_sort(arr: list[int]) -> tuple[list[int], int]:
        if len(arr) <= 1:
            return arr[:], 0
        mid = len(arr) // 2
        left, inv_left = merge_sort(arr[:mid])
        right, inv_right = merge_sort(arr[mid:])
        merged: list[int] = []
        i = j = 0
        inversions = inv_left + inv_right
        while i < len(left) and j < len(right):
            if left[i] <= right[j]:
                merged.append(left[i])
                i += 1
            else:
                merged.append(right[j])
                inversions += len(left) - i
                j += 1
        merged.extend(left[i:])
        merged.extend(right[j:])
        return merged, inversions

    return merge_sort(list(data))[1]


def measure_algorithm(steps: Iterable[Step]) -> AlgorithmMetrics:
    """Aggregate counters describing a sequence of algorithm steps.

    Every :class:`~app.core.step.Step` is tallied exactly once, so the
    per-operation ``op_counts`` always sums to ``total``.

    Returns an :class:`AlgorithmMetrics` mapping with these keys:

    ``total``
        Number of steps in the trace.
    ``comparisons``
        Steps whose op is ``compare`` or ``merge_compare``.
    ``swaps``
        Steps whose op is ``swap``.
    ``non_adjacent_swaps``
        Swaps whose first two indices are not adjacent (``abs(i - j) != 1``); a
        subset of ``swaps`` that highlights long-distance moves.
    ``writes``
        Value-placement steps: ops ``set``, ``shift`` **or** ``write``.
    ``confirms``
        Steps whose op is ``confirm`` (element locked in its final position).
    ``op_counts``
        ``collections.Counter`` mapping every observed op name to its count.
    """
    comparisons = swaps = confirms = writes = non_adjacent_swaps = 0
    op_counts: Counter[str] = Counter()
    total = 0
    for step in steps:
        total += 1
        op_counts[step.op] += 1
        if step.op in {"compare", "merge_compare"}:
            comparisons += 1
        elif step.op == "swap":
            swaps += 1
            if len(step.indices) >= 2:
                i, j = step.indices[:2]
                if abs(i - j) != 1:
                    non_adjacent_swaps += 1
        elif step.op in {"set", "shift", "write"}:
            writes += 1
        elif step.op == "confirm":
            confirms += 1
    return {
        "total": total,
        "comparisons": comparisons,
        "swaps": swaps,
        "non_adjacent_swaps": non_adjacent_swaps,
        "writes": writes,
        "confirms": confirms,
        "op_counts": op_counts,
    }
