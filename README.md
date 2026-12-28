# PySort Visualizer

PySort is an educational desktop app built with Python and PyQt6 that lets you explore how sorting algorithms work. 

Step through each algorithm, pause to inspect a swap, rewind to revisit a step, or compare any two algorithms side by side to see how they perform on different inputs.

## Demo

Watch how different algorithms sort the same set of numbers.

<p align="center">
  <a href="img/demo.mp4"><img src="img/demo.gif" width="720" alt="Bubble Sort, then Quick Sort, followed by Bubble Sort and Selection Sort side by side"></a>
</p>

**Playback** tracks the animation. **Sort CPU** shows how much CPU time the sort takes, including the work of generating each step. Use **Benchmark** to save the results.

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
| Use the timeline to revisit a step and read the algorithm notes. | Track comparisons and swaps for both algorithms as they run. |

[Browse the screenshot gallery](docs/gallery.md)

## Documentation

- [User guide](docs/usage.md) · Choose an input, control playback, and save results.
- [Algorithm catalog](docs/algorithms.md) · See how each algorithm works and compare stability and complexity.
- [Architecture](ARCHITECTURE.md) · Learn how PySort records and replays each step.
- [Development](docs/development.md) · Set up a development environment, run tests, and collect metrics.

[Educator Non-Commercial License](LICENSE.txt)
