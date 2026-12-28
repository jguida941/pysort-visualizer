"""What is said and marked at a step agrees with the bars that are on screen at that step."""

from __future__ import annotations

import re

import pytest

from app.algos.registry import INFO, REGISTRY, load_all_algorithms
from app.core.run import Dataset, Run
from app.core.step import Step

load_all_algorithms()

INPUTS = [(2, 3, 1), (5, 4, 3, 2, 1), (4, 4, 1, 4, 2), (-3, 7, -8, 0), tuple(range(40, 0, -1))]
SORTS = sorted(name for name, info in INFO.items() if info.comparison)
COMPARISONS = ("compare", "merge_compare")
PLACED = re.compile(r"(-?\d+) \(index (\d+)\)")
TOLD = re.compile(r"Comparing (-?\d+) \([^)]+\) with (-?\d+) \([^)]+\)")


def shown(name, values):
    """Every position of a run, forward and then back again, with the step that led there."""
    run = Run(Dataset(values), name)
    for step in REGISTRY[name](list(values)):
        run.append(step)
    for position in [*range(1, len(run.steps) + 1), *range(len(run.steps), 0, -1)]:
        run.seek(position)
        yield position, run


@pytest.mark.parametrize("values", INPUTS, ids=lambda v: f"{len(v)} values from {v[0]}")
@pytest.mark.parametrize("name", SORTS)
def test_a_compared_value_is_placed_exactly_where_it_is_shown(name, values):
    for position, run in shown(name, values):
        step, view = run.steps[position - 1], run.view
        if step.op not in COMPARISONS:
            continue
        told = [int(value) for value in TOLD.match(view.narration).groups()]
        there = [(v, i) for v, i in zip(told, step.indices, strict=True) if view.array[i] == v]
        placed = [(int(v), int(i)) for v, i in PLACED.findall(view.narration)]
        assert placed == there, (view.narration, view.array)
        assert view.highlights["compare"] == tuple(i for _, i in there) != (), view.narration
        assert view.focus == ("compare", view.highlights["compare"])


@pytest.mark.parametrize("name", SORTS)
def test_the_values_told_are_the_ones_that_were_compared(name):
    compared = []

    class Value(int):
        def __lt__(self, other):
            compared.append({int(self), int(other)})
            return int(self) < int(other)

        def __le__(self, other):
            compared.append({int(self), int(other)})
            return int(self) <= int(other)

        def __gt__(self, other):
            compared.append({int(self), int(other)})
            return int(self) > int(other)

        def __ge__(self, other):
            compared.append({int(self), int(other)})
            return int(self) >= int(other)

        def __ne__(self, other):
            compared.append({int(self), int(other)})
            return int(self) != int(other)

    values = INPUTS[-1]
    run = Run(Dataset(values), name)
    told = []
    for step in REGISTRY[name]([Value(v) for v in values]):
        run.append(step)
        if step.op in COMPARISONS:
            told.append({int(v) for v in TOLD.match(run.view.narration).groups()})
    assert told == compared


@pytest.mark.parametrize("values", INPUTS, ids=lambda v: f"{len(v)} values from {v[0]}")
@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_the_key_and_the_pivot_are_marked_only_while_they_are_there(name, values):
    marked_as = {}
    for position, run in shown(name, values):
        view = run.view
        step = run.steps[position - 1]
        for marker in ("key", "pivot"):
            if step.op == marker:
                assert view.highlights[marker] == step.indices
                marked_as[marker, position] = [view.array[i] for i in step.indices]
            last = max((p for m, p in marked_as if m == marker and p <= position), default=None)
            there = [view.array[i] for i in view.highlights[marker]]
            assert there == [] or there == marked_as[marker, last], (step, view.array)


@pytest.mark.parametrize("marker", ["key", "pivot"])
@pytest.mark.parametrize("op", ["set", "shift", "write", "swap"])
def test_a_marker_goes_with_the_value_of_its_bar(marker, op):
    """For every step that changes a bar, also in a sort that is added later."""
    for changed, marked in ((0, (2,)), (2, ())):
        run = Run(Dataset((5, 4, 3)), "")
        run.append(Step(marker, (2,), 3 if marker == "key" else None))
        run.append(
            Step(op, (changed, 1) if op == "swap" else (changed,), None if op == "swap" else 9)
        )
        assert run.view.highlights[marker] == marked
