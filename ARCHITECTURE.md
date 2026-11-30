# PySort architecture

A sort is a Python generator that mutates a working copy of the input and yields a frozen `Step` for each operation it wants to show. Both workspaces consume that same interface. The algorithms can also run headlessly, which lets tests compare the replayed result with Python’s `sorted()`. [Step definition](src/app/core/step.py) · [Replay property test](tests/test_algorithms_property.py)

## From a swap to a frame

1. **Generate.** On input `[5, 2, 9, 1, 6]`, Bubble Sort first yields `Step("compare", (0, 1))`, then `Step("swap", (0, 1), (5, 2))`. Recording the indices and values gives the UI enough information to highlight the comparison and narrate the swap. [Bubble Sort](src/app/algos/bubble.py)
2. **Play.** The player advances on a Qt timer or a manual step. The visualizer applies the operation to its display array, updates the counters and highlights, and repaints the canvas. Logical playback time follows the step rate. Wall time measures elapsed playback. [Player](src/app/core/player.py) · [Visualizer and canvas](src/app/core/base.py)
3. **Revisit.** The visualizer keeps the steps and periodically saves the array and its comparison, swap, and write counts. Seeking restores the closest preceding checkpoint and reapplies steps up to the requested position. The same recorded operations feed the CSV and JSON exporters. [Visualizer and exporters](src/app/core/base.py) · [Headless replay](src/app/core/replay.py)

## Workspaces

- **Single Visualizer** hosts one visualizer. Selecting an algorithm in the sidebar changes the active generator and its details. [Single window](src/app/ui_single/window.py)
- **Compare Mode** gives each pane a copy of the same input. A shared controller sends play, pause, reset, and step commands to both. Each pane keeps its own generator, position, and counters, so one sort can finish while the other continues. [Compare window](src/app/ui_compare/window.py) · [Controller](src/app/ui_compare/controller.py) · [Pane interface](src/app/ui_shared/pane.py)

## Where to make a change

| Change | Start here |
| --- | --- |
| Add a sort | Implement a generator, decorate it with `@register(AlgoInfo(...))`, and add its module to `_ALGO_MODULES`. The metadata supplies the name, complexity bounds, and details shown in the app. [Registry](src/app/algos/registry.py) |
| Add a preset | Add a generator and a `Preset` entry to `PRESETS`. Use the supplied random-number generator so a seed reproduces the dataset. [Presets](src/app/presets/__init__.py) |
| Change colors or spacing | The design system defines the palette and shared tokens. The stylesheet applies them to Qt widgets. [Design system](src/app/ui_shared/design_system.py) · [Stylesheet](src/app/ui_shared/professional_theme.py) |
| Change playback defaults | `VizConfig` sets the array bounds, FPS range, and checkpoint interval. It reads `config/` keys from Qt settings, then checks corresponding `SORT_VIZ_*` environment variables for unset keys. [Configuration](src/app/core/base.py) |

The [native radix experiment](native/radix_simd.cpp) is a standalone NEON prototype. The GUI uses the [Python implementation](src/app/algos/radix_lsd.py).

[Development setup and checks](docs/development.md) · [Algorithm catalog](docs/algorithms.md)
