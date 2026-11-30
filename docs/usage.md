# User guide

Start PySort with the [quick start](../README.md#run-locally). The launcher opens either **Single Visualizer** or **Compare Mode**.

## Follow your first swap

1. Open **Single Visualizer** and choose **Bubble Sort** in the sidebar.
2. Paste `5, 2, 9, 1, 6` in the array field. Wait about 1.5 seconds for the bars to update.
3. Click **Step forward** in the toolbar once to compare 5 and 2, then again to see them trade places. The bars now read `2, 5, 9, 1, 6`.
4. Use **Play** to continue and **FPS** to change the speed. After the run, drag the timeline back to the first swap to see the comparison and swap counters at that point.

With focus outside the array field, **←** and **→** step through the run and **Space** pauses or resumes. **Show values** labels the bars and **HUD** overlays the counters on the canvas. The **Details** pane describes the selected algorithm. For the light palette, choose **View → High Contrast Mode**. PySort remembers settings including the theme, FPS, preset, and last custom array.

## Compare two algorithms

Open **Compare Mode**, choose a sort in each selector, and enter one array for both. Try **Bubble Sort** and **Selection Sort** on the five values above. Press **Start** to run both, or advance one step at a time. Watch the swap counters as Bubble Sort exchanges neighbors and Selection Sort looks for the smallest remaining value.

To repeat a generated run, choose a preset, enter a seed, and click **Generate**. Reuse the preset, seed, array length, and value bounds to reproduce the input. The presets are **Random (uniform)**, **Nearly sorted**, **Reverse sorted**, **Reverse run**, **Few unique**, and **Sorted ascending**. **Reverse run** puts an ascending stretch inside a mostly descending array.

## Save a run

In Single Visualizer, use **Export** to choose a format.

| Format | What you get |
| --- | --- |
| CSV | One row per recorded step with its index, operation, array positions, and payload. |
| JSON | The initial array, algorithm, preset, seed, configuration, and recorded steps. |
| PNG | A still image of the current canvas. |
| GIF | A looping animation sampled from the recorded steps. Play to the end first for a complete run. |

After a run finishes, **Benchmark** saves a CSV with operation counts, timing, and a sorted-result check. Single Visualizer saves the last completed run. Compare Mode requires both panes to finish and writes one row per side. The timing columns distinguish a separate timed execution of the algorithm from logical playback time and elapsed wall time. For a multi-seed comparison, use the [offline metrics tool](development.md#verify-metrics).

To [report a bug](https://github.com/jguida941/pysort-visualizer/issues), include the workspace, algorithm, preset and seed or custom input, and the step where the result changed. Attach a trace if available.
