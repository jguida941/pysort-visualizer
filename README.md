# PySort Visualizer

PySort is an educational desktop app built with Python and PyQt6 that helps you visualize how sorting algorithms work.

Step through an algorithm, pause to inspect a swap, or rewind to see how the values change. Compare two algorithms side by side to see which runs faster on the same input.

## Demo

<p align="center">
  <a href="img/demo.mp4"><img src="img/demo.gif" width="720" alt="Bubble Sort, then Quick Sort, followed by Bubble Sort and Selection Sort side by side"></a>
</p>

Track execution time, comparisons, swaps, and writes for each algorithm. Select **Benchmark** to export the results to a CSV file.

## Run locally

You’ll need Git and Python 3.10 or newer. Run these commands in a terminal to start PySort.

```sh
git clone https://github.com/jguida941/pysort-visualizer.git
cd pysort-visualizer
python3 scripts/run.py
```

On Windows, replace the last command with `py -3 scripts/run.py`.

The first time you start PySort, the launcher creates a virtual environment and installs the required packages.

## Explore the app

| Single Visualizer | Compare Mode |
| :---: | :---: |
| [<img src="img/single-view.png" width="400" alt="Bubble Sort with highlighted bars, a timeline, and algorithm notes">](img/single-view.png) | [<img src="img/compare-view.png" width="400" alt="Bubble Sort and Selection Sort with separate operation counters">](img/compare-view.png) |
| Step through a sorting algorithm and learn how it works. | Run two algorithms on the same input and compare their performance. |

[Browse the screenshot gallery](docs/gallery.md)

## Documentation

- [User guide](docs/usage.md) · Choose an input, control playback, and save results.
- [Algorithm catalog](docs/algorithms.md) · See how each algorithm works and compare stability and complexity.
- [Architecture](ARCHITECTURE.md) · Learn how PySort records and replays each step.
- [Development](docs/development.md) · Set up a development environment, run tests, and collect metrics.
- [Contributing](.github/CONTRIBUTING.md) — get maintainer approval on the issue before starting a patch.

[Educator Non-Commercial License](LICENSE.txt)
