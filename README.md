# PySort Visualizer

Watch how 13 sorting algorithms rearrange the same numbers. This PyQt6 desktop app lets you pause on a comparison, step back through a swap, or run two algorithms side by side and count how much work each does.

## Demo

Watch Bubble Sort swap neighbors, then Quick Sort partition the same 16 values around a pivot. The demo ends with two algorithms running side by side.

<p align="center">
  <a href="img/demo.mp4"><img src="img/demo.gif" width="720" alt="Animated demo of Bubble Sort, Quick Sort, and side-by-side playback"></a>
</p>

[Watch the full-resolution video (MP4, 21.5 seconds)](img/demo.mp4) · [Watch Bubble Sort alone (MP4, 8 seconds)](img/pysort-visualizer.mp4)

**Time** shows playback progress. At 30 steps per second, Bubble Sort takes 199 steps and displays 6.63 seconds. Use **Benchmark** to measure execution time.

## Run locally

With Python 3.10 or newer on a desktop, clone the repository and start the launcher.

```sh
git clone https://github.com/jguida941/pysort-visualizer.git
cd pysort-visualizer
python3 scripts/run.py
```

On Windows, use `py -3 scripts/run.py` for the last command. The launcher creates a virtual environment and installs the dependencies on first use.

| Single Visualizer | Compare Mode |
| :---: | :---: |
| [<img src="img/single-view.png" width="400" alt="Bubble Sort with highlighted bars, a timeline, and algorithm notes">](img/single-view.png) | [<img src="img/compare-view.png" width="400" alt="Bubble Sort and Selection Sort with separate operation counters">](img/compare-view.png) |
| Scrub through one run. | Step both sorts through the same input. |

[Browse the screenshot gallery](docs/gallery.md)

## Documentation

- [User guide](docs/usage.md) — datasets, playback controls, exports, and benchmarks.
- [Algorithm catalog](docs/algorithms.md) — what to watch for in each sort, with stability and complexity at a glance.
- [Architecture](ARCHITECTURE.md) — how a sorting step becomes a frame and how replay works.
- [Development](docs/development.md) — environment setup, tests, and offline metrics.

[Educator Non-Commercial License](LICENSE.txt)
