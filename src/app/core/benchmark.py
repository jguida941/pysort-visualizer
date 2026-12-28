"""Measure the instrumented sorting generator without the Qt playback loop."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from statistics import median
from time import thread_time_ns

from app.core.step import Step

TRIALS = 7
BENCHMARK_COLUMNS = [
    "algo",
    "context",
    "run",
    "preset",
    "seed",
    "n",
    "steps",
    "comparisons",
    "swaps",
    "writes",
    "duration_cpu_ms",
    "duration_visual_ms",
    "duration_wall_ms",
    "sorted",
    "error",
    "playback_sorted",
    "cpu_trials",
]


@dataclass(frozen=True)
class Measurement:
    median_ns: int | None
    trials: int
    error: str = ""

    def display(self) -> str:
        if self.median_ns is None:
            return "Failed"
        if self.median_ns < 1000:
            return "<1 µs"
        if self.median_ns < 1_000_000:
            return f"{self.median_ns / 1000:.1f} µs"
        return f"{self.median_ns / 1_000_000:.2f} ms"


def measure_sort(
    algorithm: Callable[[list[int]], Iterator[Step]], source: tuple[int, ...], steps: int
) -> Measurement:
    """Check one warmup and every sample. Never average away an invalid run."""
    expected = sorted(source)
    samples: list[int] = []
    for trial in range(TRIALS + 1):
        data = list(source)
        _count = 0
        try:
            start = thread_time_ns()
            for _count, _ in enumerate(algorithm(data), 1):
                pass
            elapsed = thread_time_ns() - start
            if data != expected:
                raise ValueError("incorrect sorted output")
            if _count != steps:
                raise ValueError(f"expected {steps} steps, got {_count}")
        except Exception as exc:
            phase = f"trial {trial}" if trial else "warmup"
            return Measurement(None, len(samples), f"{phase}: {type(exc).__name__}: {exc}")
        if trial:
            samples.append(elapsed)
    return Measurement(int(median(samples)), len(samples))
