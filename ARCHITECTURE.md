# PySort architecture

A sort is a Python generator that mutates a working copy of the input and yields a frozen `Step` for each operation it wants to show. Both workspaces consume that same interface. The algorithms can also run headlessly, which lets tests compare the replayed result with Python’s `sorted()`. [Step definition](src/app/core/step.py) · [Replay property test](tests/test_algorithms_property.py)

## From a swap to a frame

1. **Generate.** On input `[5, 2, 9, 1, 6]`, Bubble Sort first yields `Step("compare", (0, 1))`, then `Step("swap", (0, 1), (5, 2))`. Recording the indices and values gives the UI enough information to highlight the comparison and narrate the swap. [Bubble Sort](src/app/algos/bubble.py)
2. **Play.** The player advances on a Qt timer or a manual step. The visualizer applies the operation to its display array, updates the counters and highlights, and repaints the canvas. Logical playback time follows the step rate. Wall time measures elapsed playback. [Player](src/app/core/player.py) · [Visualizer and canvas](src/app/core/base.py)
3. **Revisit.** The visualizer keeps the steps and periodically saves the array and its comparison, swap, and write counts. Seeking restores the closest preceding checkpoint and reapplies steps up to the requested position. The same recorded operations feed the CSV and JSON exporters. [Visualizer and exporters](src/app/core/base.py) · [Headless replay](src/app/core/replay.py)

## Workspaces

- **Single Visualizer** hosts one visualizer. Selecting an algorithm in the sidebar changes the active generator and its details. [Single window](src/app/ui_single/window.py)
- **Compare Mode** gives each pane a copy of the same input. A shared controller sends play, pause, reset, and step commands to both. Each pane keeps its own generator, position, and counters, so one sort can finish while the other continues. [Compare window](src/app/ui_compare/window.py) · [Controller](src/app/ui_compare/controller.py) · [Pane interface](src/app/ui_shared/pane.py)

## Who owns what

Each fact about a run has one owner. Other parts read it from there and keep no copy.

| Fact | Owner |
| --- | --- |
| The array with its preset and seed | `Dataset`. It is replaced as a whole and never changed. [Run and dataset](src/app/core/run.py) |
| The steps, the position on screen, and the array, counters, highlights and narration at that position | `Run`. A new dataset or another algorithm makes a new run, so nothing from an earlier run can reach the screen. [Run and dataset](src/app/core/run.py) |
| Whether playback is running, and at which speed | `Player`. The controls follow its signals. [Player](src/app/core/player.py) |
| An edit in the data fields that is not on screen yet | `PendingEdit`. Play and Step use a waiting edit at once. Otherwise it is applied after a pause in typing. [Pending edit](src/app/ui_shared/pending_edit.py) |
| The seed for the next generated array | `SeedField`. Both modes use it. [Seed field](src/app/ui_shared/seed_field.py) |
| The array that both Compare panes show | The Compare view. It gives both panes each new dataset together. [Compare window](src/app/ui_compare/window.py) |
| Where settings are saved | `set_app_identity`. [Settings](src/app/ui_shared/settings.py) |

Exports work from a copy of the run that was on screen when **Export** was chosen. [Exporters](src/app/core/export.py)

## Where to make a change

| Change | Start here |
| --- | --- |
| Add a sort | Implement a generator, decorate it with `@register(AlgoInfo(...))`, and add its module to `_ALGO_MODULES`. The metadata supplies the name, complexity bounds, and details shown in the app. [Registry](src/app/algos/registry.py) |
| Add a preset | Add a generator and a `Preset` entry to `PRESETS`. Use the supplied random-number generator so a seed reproduces the dataset. [Presets](src/app/presets/__init__.py) |
| Change colors or spacing | The design system defines the palette and shared tokens. The stylesheet applies them to Qt widgets. [Design system](src/app/ui_shared/design_system.py) · [Stylesheet](src/app/ui_shared/professional_theme.py) |
| Change playback defaults | `VizConfig` sets the array bounds, FPS range, and checkpoint interval. It reads `config/` keys from Qt settings, then checks corresponding `SORT_VIZ_*` environment variables for unset keys. [Configuration](src/app/core/base.py) |

The GUI sorts with the [Python radix implementation](src/app/algos/radix_lsd.py). The [NEON prototype](native/radix_simd.cpp) next to it is unused: it filters small primes and does not sort.

[Development setup and checks](docs/development.md) · [Algorithm catalog](docs/algorithms.md)
