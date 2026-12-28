"""Every algorithm sorts the edge cases, and its steps replay to the same result."""

import random

import pytest

from app.algos.registry import REGISTRY, load_all_algorithms
from app.core.replay import apply_step_sequence

load_all_algorithms()

CASES = [
    [],
    [1],
    [1, 1, 1, 1],
    [5, 4, 3, 2, 1],
    [1, 2, 3, 4, 5],
    [-5, -1, 0, 3, 10],
    [random.Random(4).randint(-100, 100) for _ in range(20)],
]


@pytest.mark.parametrize("values", CASES, ids=str)
@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_steps_replay_to_the_sorted_array(name, values):
    steps = list(REGISTRY[name](list(values)))
    assert apply_step_sequence(list(values), steps) == sorted(values)
