# User guide

Start PySort with the [quick start](../README.md#run-locally). The launcher opens either **Single Visualizer** or **Compare Mode**.

## Follow your first swap

1. Open **Single Visualizer** and choose **Bubble Sort** in the sidebar.
2. Paste `5, 2, 9, 1, 6` in the array field. Wait about 1.5 seconds for the bars to update.
3. Click **Step forward** in the toolbar once to compare 5 and 2, then again to see them trade places. The bars now read `2, 5, 9, 1, 6`.
4. Use **Play** to continue and **FPS** to change the speed. After the run, drag the timeline back to the first swap to see the comparison and swap counters at that point.

With focus outside the array field, **←** and **→** step through the run and **Space** pauses or resumes. The text under the bars describes the current step. A value it calls **held** has been picked up by the sort, and its old place may already show another value. **Show values** labels the bars and **HUD** overlays the counters on the canvas. The **Details** pane describes the selected algorithm. For the light palette, choose **View → High Contrast Mode**. PySort remembers settings including the theme, FPS, preset, and last custom array.

## Compare two algorithms

Open **Compare Mode**, choose a sort in each selector, and enter one array for both. Try **Bubble Sort** and **Selection Sort** on the five values above. Press **Start** to run both, or advance one step at a time. The data fields are locked during a run. Choosing another sort takes both panes back to the start. Watch the swap counters as Bubble Sort exchanges neighbors and Selection Sort looks for the smallest remaining value.

To repeat a generated run, choose a preset, enter a seed, and click **Generate**. Reuse the preset, seed, array length, and value bounds to reproduce the input. If you leave the seed blank, each new array gets a new seed, which the field shows. The presets are **Random (uniform)**, **Nearly sorted**, **Reverse sorted**, **Reverse run**, **Few unique**, and **Sorted ascending**. **Reverse run** puts an ascending stretch inside a mostly descending array.

## Save a run

In Single Visualizer, use **Export** to choose a format.

| Format | What you get |
| --- | --- |
| CSV | One row per recorded step with its index, operation, array positions separated by spaces, and payload. |
| JSON | The initial array, algorithm, preset, seed, configuration, and recorded steps. |
| PNG | A still image of the current canvas. |
| GIF | A looping animation sampled from the recorded steps. Play to the end first for a complete run. |

## Execution time and benchmarks

**Execution Time** appears after the sort finishes. PySort runs the algorithm once to warm up, then takes the median CPU time of seven runs on fresh copies of the original input. The clock includes generating and consuming the steps. It excludes copying the input, checking the result, drawing the bars and waiting between frames. Measurements can vary between runs, especially for small inputs.

Compare Mode uses the same input for both algorithms and measures each separately. The two panes can finish at different times. Once both measurements are ready, **Benchmark** saves one CSV row per pane. Single Visualizer saves one row. Exporting reuses the displayed measurement at higher precision.

| CSV field | Meaning |
| --- | --- |
| `duration_cpu_ms` | Median CPU time in milliseconds. The display uses microseconds for short runs. |
| `duration_visual_ms` | Playback position at completion, in milliseconds. |
| `duration_wall_ms` | Elapsed playback time in milliseconds, excluding pauses. |
| `playback_sorted` | Whether the displayed array matched the sorted input at completion. |
| `sorted`, `error`, `cpu_trials` | Whether all benchmark checks passed, the first failure if any, and the number of successful timed trials. |

If the warmup or any trial raises an exception, produces the wrong values or differs from the recorded step count, **Execution Time** shows **Failed**. The CSV leaves the CPU duration blank and records the error. Resetting or changing the algorithm clears the previous measurement.

For operation counts across multiple seeds, use the [offline metrics tool](development.md#verify-metrics). It leaves timing fields blank.

To [report a bug](https://github.com/jguida941/pysort-visualizer/issues), include the workspace, algorithm, preset and seed or custom input, and the step where the result changed. Attach a trace if available.
