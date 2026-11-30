# Development

## Set up the environment

Use Python 3.10 or newer. The [launcher](../README.md#run-locally) creates `.venv` and installs the GUI dependencies. For manual setup from the project root, create and activate a virtual environment, then install the runtime dependencies and developer tools.

**macOS or Linux**

```sh
python3 -m venv .venv
source .venv/bin/activate
```

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**All platforms**

```sh
python -m pip install -r requirements.txt -e ".[dev]"
python main.py
```

## Run checks

```sh
python -m pytest
python -m ruff check src tests
python -m black --check src tests
python -m mypy src
```

For a change to a sort, start with the [property tests](../tests/test_algorithms_property.py), which replay its steps and compare the resulting array with Python’s `sorted()`. For UI changes, see the [compare-mode tests](../tests/test_compare_integration.py) and [export tests](../tests/test_export_serialization.py).

## Verify metrics

Run the same preset with two seeds to compare operation counts across all registered algorithms. The table includes the starting inversion count, comparisons, swaps, writes, and whether each result is sorted. Add `--csv results.csv` to save the rows.

```sh
python scripts/dev/verify_metrics.py --preset reverse_run --seed 34554345 34554346
```

Use `--list-presets` or `--list-algos` to see valid names. To compare timing for a completed visual run, use the [Benchmark control](usage.md#save-a-run).

## Diagnose a run

In Single Visualizer, **View → Show Debug Panel** displays the player state and recent steps. The app writes a rotating `sorting_viz.log` to the platform log directory when `platformdirs` is available and uses `logs/` in the working directory as a fallback.

[Architecture and extension points](../ARCHITECTURE.md) · [User guide](usage.md)
