"""One sorting run: the array it started from and everything that follows from it.

A ``Dataset`` is an array together with the preset and seed it came from. It cannot
be changed, only replaced. A ``Run`` owns the steps recorded for one dataset, the
position that is shown, and the array, counters, highlights and narration at that
position. A new dataset, or another algorithm, means a new ``Run``, so nothing that
belongs to an earlier run can reach the array on screen.

This module does not use Qt.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from itertools import islice
from typing import Any

from app.core.step import Step

CUSTOM = "custom"

# Which legend colour the bars named by a step are painted in.
_COLOUR_OF_OP = {
    "compare": "compare",
    "merge_compare": "compare",
    "swap": "swap",
    "pivot": "pivot",
    "merge_mark": "merge",
    "set": "merge",
    "write": "merge",
    "shift": "shift",
    "key": "key",
}


class ArrayTextError(ValueError):
    """The text in an array field is not a usable array."""


@dataclass(frozen=True)
class Dataset:
    values: tuple[int, ...] = ()
    preset: str = CUSTOM
    seed: int | None = None


def parse_values(text: str, limit: int) -> tuple[int, ...]:
    """Read whole numbers separated by commas. Blank text gives ``()``."""
    try:
        values = tuple(int(part) for part in text.split(",") if part.strip())
    except ValueError as exc:
        raise ArrayTextError("Enter whole numbers separated by commas, such as 5,2,9.") from exc
    if len(values) > limit:
        raise ArrayTextError(f"Enter at most {limit} values. This array has {len(values)}.")
    return values


def parse_seed(text: str) -> int | None:
    """Read a seed. Blank text gives ``None``."""
    try:
        seed = int(text) if text.strip() else None
    except ValueError as exc:
        raise ValueError("Seed must be an integer") from exc
    if seed is not None and seed < 0:
        raise ValueError("Seed must be non-negative")  # Python would treat -5 as 5
    return seed


def format_values(values: tuple[int, ...] | list[int]) -> str:
    return ",".join(str(v) for v in values)


def _no_highlights() -> dict[str, tuple[int, ...]]:
    return {"compare": (), "swap": (), "pivot": (), "merge": (), "key": (), "shift": ()}


@dataclass
class _View:
    """What is shown at one position of a run."""

    array: list[int]
    comparisons: int = 0
    swaps: int = 0
    writes: int = 0
    highlights: dict[str, tuple[int, ...]] = field(default_factory=_no_highlights)
    # The colour of the current step, and the bars it names.
    focus: tuple[str, tuple[int, ...]] | None = None
    # The values a merge reads from. The array itself is overwritten meanwhile.
    merging: tuple[int, ...] = ()
    narration: str = ""

    def copy(self) -> _View:
        return _View(
            list(self.array),
            self.comparisons,
            self.swaps,
            self.writes,
            dict(self.highlights),
            self.focus,
            self.merging,
            self.narration,
        )

    def apply(self, step: Step) -> None:
        self.narration = self.describe(step)
        op, idx, marks = step.op, step.indices, self.highlights
        changed: tuple[int, ...] = ()
        if op in ("compare", "merge_compare"):
            self.comparisons += 1
            marks["compare"] = tuple(i for _, i, shown in self._compared(step) if shown)
            if op == "merge_compare":
                marks["merge"] = (step.payload,) if isinstance(step.payload, int) else ()
        elif op == "swap":
            self.swaps += 1
            i, j = changed = idx
            self.array[i], self.array[j] = self.array[j], self.array[i]
            marks["swap"] = idx
            marks["shift"] = ()
        elif op in ("set", "shift", "write"):
            if not isinstance(step.payload, int):
                raise ValueError(f"{op} step requires int payload")
            self.writes += 1
            self.array[idx[0]] = step.payload
            changed = idx[:1]
            marks["shift"] = changed if op == "shift" else ()
            marks["merge"] = () if op == "shift" else changed
        elif op == "pivot":
            marks["pivot"] = idx
        elif op == "merge_mark":
            lo, hi = idx
            marks["merge"] = tuple(range(lo, hi + 1))
            self.merging = tuple(self.array)
        elif op == "key":
            marks["key"] = idx
        elif op not in ("note", "confirm"):
            raise ValueError(f"Unknown step op: {op}")
        # A bar that got another value is no longer the key or the pivot.
        for marker in ("key", "pivot"):
            marks[marker] = tuple(i for i in marks[marker] if i not in changed)
        colour = _COLOUR_OF_OP.get(op)
        self.focus = (colour, marks[colour]) if colour else None

    def _compared(self, step: Step) -> list[tuple[int | None, int, bool]]:
        """Each compared value, its index, and whether that bar shows it.

        A sort can hold a value while another one already stands in its place.
        """

        def at(source: list[int] | tuple[int, ...], i: int) -> int | None:
            return source[i] if 0 <= i < len(source) else None

        values = step.payload
        if not isinstance(values, tuple):
            merging = step.op == "merge_compare" and self.merging
            values = tuple(at(merging or self.array, i) for i in step.indices)
        pairs = zip(values, step.indices, strict=False)
        return [(value, i, at(self.array, i) == value) for value, i in pairs]

    def describe(self, step: Step) -> str:
        """Say what ``step`` does to the array as it is now."""
        op, idx, payload = step.op, step.indices, step.payload

        def value(i: int) -> int | None:
            return self.array[i] if 0 <= i < len(self.array) else None

        try:
            if op in ("compare", "merge_compare"):
                first, second = (
                    f"{number} (index {i})" if shown else f"{number} (held)"
                    for number, i, shown in self._compared(step)
                )
                place = ""
                if op == "merge_compare":
                    place = f" for position {payload if isinstance(payload, int) else '?'}"
                return f"Comparing {first} with {second}{place}."
            if op == "swap":
                i, j = idx
                if isinstance(payload, tuple) and len(payload) == 2:
                    return f"Swapping {payload[0]} (index {i}) with {payload[1]} (index {j})."
                return f"Swapping elements at indices {i} and {j}."
            if op == "set":
                return f"Setting index {idx[0]} from {value(idx[0])} to {payload}."
            if op == "shift":
                return f"Shifting {payload} into index {idx[0]}."
            if op == "write":
                return f"Writing {payload} at index {idx[0]}."
            if op == "note":
                return payload if isinstance(payload, str) else ""
            if op == "pivot":
                return f"Selecting {value(idx[0])} at index {idx[0]} as the pivot."
            if op == "merge_mark":
                lo, hi = idx
                return f"Marking merge range {lo} – {hi}."
            if op == "key":
                if not idx:
                    return "Key placement complete."
                return f"Tracking key {payload} (target index {idx[0]})."
            if op == "confirm" and idx:
                return f"Confirming index {idx[0]} as sorted."
        except (IndexError, ValueError, TypeError):
            return ""
        return ""


class Run:
    """The steps of one algorithm on one dataset, and the position that is shown."""

    def __init__(self, dataset: Dataset, algorithm: str = "", *, stride: int = 200) -> None:
        self.dataset = dataset
        self.algorithm = algorithm
        self.steps: list[Step] = []
        self.position = 0
        self.view = _View(list(dataset.values))
        # Set by start(): where further steps come from, and the number of the run.
        self.source: Iterator[Step] | None = None
        self.number: int | None = None
        # Known before the end only when the steps were recorded in advance.
        self.total: int | None = None
        self.finished = False
        # The measurement that belongs to this run, once it has finished.
        self.record: dict[str, Any] | None = None
        self._stride = max(1, stride)
        self._checkpoints: list[tuple[int, _View]] = [(0, self.view.copy())]

    # ---------- where the steps come from

    def start(
        self, number: int, generate: Callable[[list[int]], Iterator[Step]], ahead: int = 0
    ) -> None:
        """Connect the sort. Up to ``ahead`` steps are worked out now, to learn the total."""
        self.number = number
        values = list(self.dataset.values)
        self.source = generate(list(values))
        if ahead:
            recorded = list(islice(self.source, ahead + 1))
            if len(recorded) > ahead:  # too long to know the total in advance
                self.source = generate(values)
            else:
                self.source = iter(recorded)
                self.total = len(recorded)

    @property
    def started(self) -> bool:
        return self.number is not None

    @property
    def at_end(self) -> bool:
        return self.position >= len(self.steps)

    @property
    def can_advance(self) -> bool:
        return not self.at_end or (self.source is not None and not self.finished)

    # ---------- moving

    def advance(self) -> bool:
        """Show the next step: a recorded one if there is one, else a new one."""
        if self.at_end:
            if self.source is None or self.finished:
                return False
            try:
                step = next(self.source)
            except StopIteration:
                self.source = None
                return False
            except Exception:
                self.source = None
                raise
            self.append(step)
        else:
            self._show_next()
        return True

    def append(self, step: Step) -> None:
        """Record ``step`` at the end of the run and show it."""
        self.steps.append(step)
        try:
            self._show_next()
        except Exception:
            self.steps.pop()
            raise

    def _show_next(self) -> None:
        self.view.apply(self.steps[self.position])
        self.position += 1
        if self.position % self._stride == 0 and self.position > self._checkpoints[-1][0]:
            self._checkpoints.append((self.position, self.view.copy()))

    def seek(self, target: int) -> None:
        """Show position ``target`` exactly as it looked the first time."""
        target = max(0, min(len(self.steps), target))
        start = min(target // self._stride, len(self._checkpoints) - 1)
        self.position, saved = self._checkpoints[start]
        self.view = saved.copy()
        while self.position < target:
            self._show_next()

    def finish(self) -> None:
        self.finished = True
        self.total = len(self.steps)

    # ---------- the result

    @property
    def shows_result(self) -> bool:
        return self.finished and self.at_end

    @property
    def is_sorted(self) -> bool:
        return self.view.array == sorted(self.dataset.values)

    def replay(self) -> Run:
        """A separate run over the same recorded steps, for exports."""
        copy = Run(self.dataset, self.algorithm, stride=self._stride)
        copy.steps = list(self.steps)
        copy.total, copy.finished = self.total, self.finished
        return copy
