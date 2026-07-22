# DESIGN — Wave 4 (S1.5 compare restyle + S1.6 hex sweep + S1.7 Primer polish + close-out)
Fable-authored, worker-ready. Prereq: Waves 2-3 committed. DO NOT COMMIT (conductor commits).
v2: adds §S1.7 (USER-AUTHORED, 2026-07-21 review session — supersedes the Wave-3 pill design
and any conflicting styling below; reference: GitHub Primer ActionList/Button).

## S1.7 — Primer-style sidebar, button hierarchy, toolbar fixes (USER-AUTHORED, authoritative)

### S1.7a Sidebar = Primer ActionList (replaces the complexity pills entirely)
The complexity labels must STOP looking like success/error pills — O(n²) is not an error and
O(n log n) is not a success. Target look (Primer ActionList):
- Whole row clickable; complexity is passive text, never button-like.
- NO pill backgrounds, NO red/green/cyan. Complexity renders as quiet right-aligned
  MONOSPACE text, ONE color for every value: theme.text_secondary. Strip the "O(...)"
  wrapper: display `n²`, `n log n`, `n + k`, `d(n + k)` (unicode superscript in DISPLAY
  only; data stays ASCII).
- Row height 40px (spec range 38-42); corner radius ≤ 6 (use theme.radius_control).
- Hover: subtle full-row background theme.list_hover.
- Selected row: theme.list_selected background + a 3px LEFT indicator bar in theme.accent
  (replaces the big blue selection block). Selected text stays theme.text.
- Group headings ("COMPARISON" etc.): small, letter-spaced, theme.text_secondary, no chevrons
  needed beyond the existing expand state.
- Delegate exposes SPEC CONSTANTS the invariants pin: ROW_HEIGHT=40, INDICATOR_PX=3,
  COMPLEXITY_TOKEN="text_secondary", MAX_RADIUS=6.
- NEW THEME TOKENS (design_system.py is the only hex owner — add to BOTH themes and the
  Wave-2 token-table test): midnight list_hover #182230, list_selected #1c2939;
  paper list_hover #eef1f5, list_selected #ddeafb. (User palette mapped onto the token
  system: user #8B98A7→text_secondary, #E2E8F0→text, #3B82F6→accent stays #4a9eff for
  system consistency; deviations are deliberate token-unification, record in report.)

### S1.7b Button hierarchy = Primer Button
- ONE blue primary button per area: Generate (data row) and Generate only. In compare:
  Generate primary; Start/Pause/Reset/Step/Benchmark become neutral (transparent bg,
  1px theme.border, hover surface_raised) — already close, but AUDIT every button so no
  second accent-filled button competes (the checked "Show values" chip must read as a
  toggle-on state, not a primary: checked = surface_raised bg + accent border + accent text,
  NOT solid accent fill).
- Toolbar QToolButton checked state matches that toggle-on treatment (global sheet edit).

### S1.7c Toolbar overflow + FPS + Export chevron + canvas floor (user-reported bugs)
- FPS cluster: the QWidgetAction holder paints the global QWidget bg (#0d1117) darker than
  the toolbar surface — give it objectName "fpsHolder" + global-sheet rule
  `#fpsHolder, #fpsHolder QLabel { background: transparent; }` (visible on real displays;
  offscreen does not reproduce — verify LIVE, not just offscreen).
- Overflow: Benchmark must never half-clip. Style `QToolBar::extension` visibly (accent
  chevron glyph or »), and set sensible minimumWidth on toolbar buttons so the extension
  popup takes over cleanly. The blank dead-looking pill at narrow widths is the unstyled
  extension button.
- Export menu indicator: `QToolButton::menu-indicator` currently paints an oversized
  chevron over the button edge — restyle (subimage right-center, small, text_secondary)
  or replace with a text "Export ▾" and `menu-indicator: none`.
- Canvas floor: VisualizationCanvas minimumHeight 220 in single mode, 160 per compare pane;
  canvas keeps the dominant splitter stretch so bars stay readable at small window sizes.

### S1.7 invariants (the jguida941 process — spec is pinned executable, builder delivers
tests/test_sidebar_spec.py; conductor extends the bank at integration):
1. Delegate spec-constant pins: ROW_HEIGHT==40, INDICATOR_PX==3, MAX_RADIUS<=6,
   COMPLEXITY_TOKEN=="text_secondary".
2. Pixel invariants (offscreen render of the sidebar viewport, both themes): NO pixel equals
   theme.danger/success/op_key (pill colors extinct in the sidebar); the selected row's
   left 3px column contains theme.accent pixels; a hovered... (hover skipped offscreen —
   assert via delegate option-state branch instead).
3. Complexity text invariant: for every child row, the painted text for the complexity
   column derives from AlgoInfo.complexity["avg"] stripped of "O()" and uses the monospace
   family + text_secondary (assert via delegate's resolved QFont/QColor helpers).
4. One-primary invariant: in each window, exactly ONE visible QPushButton carries the
   #primary/#generate_button accent-filled style (walk the tree, count).
5. FPS holder invariant: fps_holder.styleSheet()/effective bg is transparent; extension
   button styled (objectName present in global sheet).
All five run in both themes; failures name the violated spec line.

## S1.5 — Compare-mode restyle (structural Race Lab stays Phase 4 — do NOT add panes/clock here)

Files: src/app/ui_compare/window.py (+ small controller.py touches if needed).
- Dataset + transport cards: 8px-grid spacing, card frames on surface tokens (already covered by
  the migrated selectors — verify visually), Generate keeps #generate_button, transport buttons
  keep #transport_button. Remove any remaining inline setStyleSheet in ui_compare (grep proof in
  report; the active-pane border was tokenized in Wave 2 — verify).
- Pane headers: algo title label styled #compare_pane_title (16px semibold), Details toggle as flat
  QToolButton. Detail scroll areas inherit app sheet.
- Benchmark flow dialogs (save dialog, "Wrote N rows" box) and any QMessageBox: confirm they
  inherit the app sheet in BOTH themes (offscreen screenshot of each).
- Compare window gains the same stat-chip treatment ONLY if trivially reachable via the shared
  base state feed (panes already paint HUD on canvas); otherwise leave HUD default ON in compare
  (panes have no chrome room) and note it. This is the single allowed judgment call in this wave.

## S1.6 — Hex-literal sweep (mechanical)

- Inventory: `grep -rEn '#[0-9a-fA-F]{3,8}\b' src/ --include='*.py' | grep -v design_system.py`.
- Classification rule: design_system.py is the ONLY file allowed to define color literals.
  Every other hit becomes a Theme/token reference — EXCEPT: (a) flip_card.py file-local styling
  (dead code, retired — leave untouched); (b) genuinely non-color hex (e.g. hashes) — justify each
  survivor in the report with file:line.
- Known leftover candidates from exploration: ui_shared/pane.py, ui_shared/debug_panel.py,
  ui_shared/constants.py, any base.py stragglers outside THEME_PRESETS/VizConfig.
- Already swept in the Wave-2 review folds (do not re-do, just verify): the canvas outline pen
  (base.py, was hardcoded #0d0f14) now draws cfg.bar_outline, wired through VizConfig +
  THEME_PRESETS per theme (commit 5353de3).
- DESIGN AMENDMENT (conductor, Wave-3 build constraint): Wave 3's new chrome (#statChips
  chips, #canvasCard, #narrationCard, sidebar complexity pills) styles itself via
  widget-level token-derived QSS re-applied in apply_theme, because the Wave-3 builder
  does not own professional_theme.py. S1.5 MIGRATES those rules into the global sheet
  (single-owner architecture) and deletes the widget-level application — the invariant
  bank's stale-theme sweep + single-owner test verify the migration.

## Wave close-out (conductor checklist, after S1.5+S1.6 reviewed)

1. python scripts/gate.py → GATE: PASS; ruff; mypy strict on touched files.
2. Screenshot matrix → scratch dir: launcher / Single / Compare × midnight / paper (offscreen
   grab()). Conductor visually reviews all six before commit.
3. Commit Wave 4, then ONE batched codex review of the whole Phase-1 diff
   (05b92dc..HEAD): use the command template in BUILD-STATE.md (gpt-5.5 xhigh fallback unless the
   5.6-sol workspace probe passes). Fold REAL-BUG findings, re-gate, commit folds.
4. Update README feature bullets + fresh img/ screenshots (launcher, single, compare) — optional,
   only if time allows; otherwise log as debt.
5. Merge to main only on the user's say-so.
