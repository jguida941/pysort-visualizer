"""Bubble Sort makes progress with every swap."""

from app.algos.registry import REGISTRY, load_all_algorithms

load_all_algorithms()


def inversions(values):
    return sum(a > b for i, a in enumerate(values) for b in values[i + 1 :])


def test_each_swap_removes_one_inversion():
    values = [5, 2, 8, 1, 9]
    for step in REGISTRY["Bubble Sort"](list(values)):
        if step.op == "swap":
            before = inversions(values)
            a, b = step.indices
            values[a], values[b] = values[b], values[a]
            assert inversions(values) == before - 1
    assert inversions(values) == 0
