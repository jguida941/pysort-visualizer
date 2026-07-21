# DESIGN — Wave 3 (S1.4): single-window shell — sidebar, toolbar, stat chips, inspector
Fable-authored, worker-ready. Prereq: Wave 2 committed — SATISFIED (5353de3): tokens +
apply_app_theme exist; SuiteWindow already takes keyword-only on_home and its apply_theme drives
apply_app_theme (preserve both through the rebuild). Line refs below refreshed against 5353de3.
One builder (it is one coherent slice). Files: src/app/ui_single/window.py, src/app/core/base.py
(_build_ui region 622-856 + small API addition), tests that assume tabs. DO NOT COMMIT.

## 1. Sidebar replaces the 13-tab QTabWidget

- SuiteWindow central widget becomes: QSplitter(H) [ sidebar | ONE AlgorithmVisualizerBase ].
  Delete the per-algorithm tab construction loop (window.py:27-42) — 13 heavy widget trees become 1.
- Sidebar: QTreeWidget, fixed width 220, header hidden, indentation 12, objectName "algoSidebar".
  Top-level items = categories (from AlgoInfo.comparison + name): "Comparison", "Non-comparison",
  "Hybrid" (Timsort Trace is Hybrid; registry key order within category = sorted). Categories
  non-selectable (Qt.ItemFlag: no ItemIsSelectable), expanded by default. Child items: algorithm
  display name; item data role UserRole = registry key.
- Complexity chip: QStyledItemDelegate on the tree draws, for child rows, the algo name left and a
  right-aligned pill with AlgoInfo.complexity["avg"] text — pill: rounded rect radius 9, 11px font,
  padding 3/8; fill/text tint by class: contains "n²"→danger @18% fill / danger text; contains
  "n log n"→success @18% / success text; else (O(n+k), O(d(n+k)), O(n))→op_key @18% / op_key text.
  Colors from get_theme(...) resolved at paint time via a small helper on the delegate.
- Selection change → `viz.set_algorithm(key, keep_dataset=True)` (see §2), and persist
  QSettings "single/selected_algo" = key. On boot: restore selection (default "Bubble Sort",
  fall back to first child if missing). Debug dock: wire ONCE to the single viz (delete the
  rebuild-on-tab-change machinery: the currentChanged hookup at window.py:42 and the
  _ensure_debug_dock/_toggle_debug_panel/_refresh_debug_panel trio at window.py:105-136).

## 2. base.py API addition: set_algorithm

`def set_algorithm(self, key: str, keep_dataset: bool = True) -> None` on AlgorithmVisualizerBase:
- Look up REGISTRY/INFO[key]; update self.title + metadata pane (_render_metadata).
- keep_dataset=True: stop playback, keep self._initial_array (and preset/seed labels), re-prime the
  step source for the new algorithm over a COPY of the same initial array (reuse the existing
  prime/reset path that Start/Generate uses — locate it in base.py; compare mode's algo combos do
  an equivalent swap in ui_compare/window.py, mirror that mechanism). Reset step index, metrics,
  checkpoints, narration, canvas highlights.
- keep_dataset=False: also regenerate from current preset+seed.
- Emits nothing new; the switch must leave the widget in the exact state a fresh Reset would.
Side-benefit to preserve: clicking through algorithms in the sidebar replays the SAME data —
apples-to-apples teaching comparison.

## 3. Toolbar + data row (replaces the 3 stacked control rows)

Row 1 — QToolBar (non-movable, floatable false, iconSize 16, objectName "mainToolbar", added via
addToolBar): actions in order:
  [⏮ to-start] [◀ step-back] [▶/⏸ play-pause (checkable, text swaps)] [▶| step-fwd] [⏭ to-end]
  | separator | FPS: QWidgetAction wrapping the existing fps slider (max width 160) + spinbox
  | separator | [Show values (checkable)] [HUD overlay (checkable, default OFF — see §4)]
  | stretch spacer | [Export ▾ QToolButton w/ menu CSV/JSON/PNG/GIF] [Benchmark].
  to-start/to-end = seek(0)/seek(total) via the existing scrub path. All actions get tooltips +
  the existing QShortcut bindings preserved (Space, arrows — verify tests/test_shortcuts.py list).
Row 2 — data row (slim QWidget, 8px padding): [array QLineEdit stretch] [preset combo 180]
  [seed QLineEdit 100] [Generate #primary]. Keep the 1.5s debounce auto-apply behavior intact.
Scrub row stays (Step x/y label + slider) directly under row 2.
Start/Pause/Reset buttons are REMOVED from the old row (transport lives in the toolbar; Reset =
to-start). Keep programmatic methods intact for tests.

## 4. Stat chips replace the HUD-by-default

- QFrame#statChips row above the canvas card: chips Comparisons / Swaps / Writes / Steps (x/y) /
  Time. Chip = QLabel pill (padding 4/10, radius 12, bg surface_raised, border 1px border_subtle):
  caption in text_secondary 11px + value in text, monospace digits. ObjectNames chipComparisons,
  chipSwaps, chipWrites, chipSteps, chipTime.
- Feed: the same state dict that feeds the canvas HUD (_get_canvas_state, base.py:1245) — update
  chips wherever canvas.update() is driven after a step/seek (single hook point; find where the
  metrics dict is produced and fan out). No new signals in this wave (MetricsRecorder is Phase 3).
- Canvas HUD overlay: default OFF; the toolbar HUD toggle re-enables it (screenshot mode). Persist
  QSettings "single/hud_visible".

## 5. Inspector + canvas card + narration

- Right panel → QTabWidget#inspector, tabs: Details (existing QTextBrowser), Steps (existing
  QListWidget), Log (existing QTextEdit). Group boxes removed. Splitter sizes: keep 3:2 stretch.
- Canvas card: wrap VisualizationCanvas in QFrame#canvasCard (bg surface, radius_card, padding 12).
  Card footer row: the legend as colored chips (small rounded swatch + label per op: Compare, Swap,
  Pivot, Merge, Key, Shift, Confirm — colors from theme op_*) replacing the old right-panel legend
  label (built ~base.py:780-790, #legend objectName at 787; text set in _update_legend_text
  ~base.py:1041).
- Narration: restyle lbl_narration as QFrame#narrationCard callout — 3px left border accent, bg
  surface_raised, radius_control, icon "ℹ", same 2-line max + hidden-when-empty behavior.

## 6. Tests

- Grep tests/ for QTabWidget / tab assumptions on SuiteWindow (test_ui_components, test_ui_launch
  is quarantined, others constructing SuiteWindow) and update to the sidebar API: helper
  `window.select_algorithm(key)` (add as public method delegating to sidebar selection) keeps tests
  readable. New tests: sidebar populates 13 algos in 3 categories; set_algorithm keeps dataset
  (same initial array before/after switch); selected algo persists via QSettings round-trip;
  chips update after stepping (values match _comparisons/_swaps/_writes).

## 7. Gates
python scripts/gate.py → GATE: PASS (update baseline ONLY if a pre-existing failing test is now
legitimately fixed — never to hide a new failure; report any baseline change explicitly).
ruff + mypy strict on touched files. Offscreen boot smoke: SuiteWindow boots, select 3 different
algorithms, step 10, seek 0, both themes. Screenshots both themes for conductor review.
