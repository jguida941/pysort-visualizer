# PHASES 3-6 — Design seeds (pinned decisions; full specs authored when each phase starts)
These are the Fable-pinned architecture decisions so later build sessions don't re-litigate them.
Items marked FABLE-REVIEW genuinely need a design pass before building; everything else is
buildable from these seeds + the roadmap in the approved plan.

## Phase 3 — Analytics
- Dependency: **pyqtgraph** (add to pyproject deps). No QtCharts, no matplotlib in-app.
- `MetricsRecorder(QObject)` in core/metrics.py: consumes applied steps, owns counters
  (comparisons/swaps/writes/op histogram), emits `metricsChanged(dict)` (batched ≤ 20Hz).
  AlgorithmVisualizerBase delegates its counters to it — checkpoints store recorder snapshots.
- Per-run precomputed series (only when trace ≤ PRECOMPUTE_STEP_CAP): cumulative
  comparisons/swaps/writes per step + inversions-remaining per step (compute during priming with a
  Fenwick/BIT over the replay — O(S log n)).
- Analytics inspector tab: two pyqtgraph plots (cumulative ops; inversions-remaining) with a
  playhead InfiniteLine synced to step index; **click-to-seek** on the plot. Op-mix as a simple
  horizontal bar list (no donut).
- Benchmark Lab dialog: sweep algorithms × sizes (2^k n=8..256) × seeds (3) on a QThread worker
  (pure-CPU measure path, no rendering); results QTableView + log-log n-vs-cpu plot with O(n),
  O(n log n), O(n²) reference slopes; least-squares exponent fit shown per algorithm.
  FABLE-REVIEW: Lab dialog layout before build.

## Phase 4 — Race Lab
- Master clock: ONE Player drives N pane adapters (panes stop owning timers). Fairness modes:
  step-parity (1 step/tick each) and time-parity (each advances by recorded per-step logical cost).
- CompareView refactor: `self._panes: list[PaneSlot]` + QGridLayout (2 default, max 4);
  settings schema compare/slot{i}/*; delete left/right hardcoding (window.py:89-90 as of
  5353de3, plus controller).
- Race UX: per-pane progress bar (% steps), live rank badges, finish banner, post-race summary
  card reusing flip_card.py (its resurrection) with metric deltas + overlaid cumulative curves
  (pyqtgraph). Vary-data mode: same algo, panes get random / nearly_sorted / reverse_sorted.
  FABLE-REVIEW: summary-card layout + rank-badge visuals.

## Phase 5 — Teach layer
- Step schema v2: optional `line: int | None` + `vars: dict[str,int] | None` fields with
  STEP_SCHEMA_VERSION = 2; serializers stay backward-compatible (absent = None). Algorithms
  annotated incrementally: bubble, insertion, selection, quick, merge first.
- Pseudocode: per-algo `PSEUDOCODE: list[str]` in each algo module, registered via AlgoInfo
  extension (new optional field). Inspector "Code" tab: QListWidget lines; current step's `line`
  highlights; vars table below (i, j, pivot, gap...).
- Explain mode: toolbar toggle → fps clamped ≤ 4, narration card expands to multi-sentence
  template ("what" + "why" using vars + comparison outcome), sorted-region invariant bracket drawn
  on canvas.
- Algorithm Library: third launcher ModeCard → QMainWindow with sidebar (reuse Wave-3 sidebar
  pattern) + per-algo page (metadata, pseudocode, mini looping marquee demo of THAT algorithm,
  when-to-use notes). Quiz + guided tours: FABLE-REVIEW (full spec needed — question generation
  from the deterministic stream, scoring, tour scripting format).

## Phase 6 — Share & 3D
- HTML export: `Export → Interactive HTML` — single self-contained file: run JSON (existing
  export) embedded + a ~300-line vanilla-JS canvas player (play/pause/scrub/speed, op colors from
  the active Theme serialized in). No external assets; must open from file:// offline.
- 3D canvas mode: pyqtgraph.opengl (GLViewWidget) alternate canvas — bars as GLBoxItems, orbit
  camera, same state-dict feed. Where 3D teaches: heap-as-tree layout mode, counting-sort
  histogram wall behind the array, merge aux-buffer as a second row. Auxiliary-structure views
  land HERE (2D fallback panels first if GL is painful). FABLE-REVIEW: 3D scene layouts.
- New deps gated to this phase: PyOpenGL (+ pyqtgraph already present from Phase 3).
