# DESIGN — Wave 4 (S1.5 compare restyle + S1.6 hex sweep + wave close-out)
Fable-authored, worker-ready. Prereq: Waves 2-3 committed. DO NOT COMMIT (conductor commits).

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
