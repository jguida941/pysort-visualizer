# BUILD-STATE — redesign-phase01 conductor handoff
Read this FIRST when resuming the redesign build (any model, any session). Last updated by the
Fable design session after Wave 1 + Phase 0.5 shipped and Wave 2's Worker A stalled mid-slice.

## Protocol (user-mandated)
- Designs are FINAL (Fable-authored; Wave 2's was codex-approved through 3 rounds). Builders
  implement them exactly; deviations need justification in the report, not silent judgment.
- Builders NEVER commit. The conductor (this session's driver) reviews diffs, runs gates, commits.
- codex review: ONE batched review at the END of each wave only (no mid-wave rounds — user
  directive). Command template below. Fold REAL-BUG findings, re-gate, commit folds.
- Gate for everything: `python scripts/gate.py` → `GATE: PASS` (per-file runner, no-new-failures
  baseline at scripts/gate_baseline.json; plain `pytest -q` works for SINGLE files but never run
  the whole suite in one process). Plus ruff + mypy strict on touched files.

## Where things stand (branch redesign-phase01)
- `05b92dc` Phase 0: write/note ops fixed end-to-end, writes metric, core/metrics.py,
  validate_registry. codex ADVERSARIAL-VERDICT: approve.
- `8270a76` Phase 0.5: 4 uncollectable test files quarantined (conftest), scripts/gate.py +
  baseline (16 pre-existing failures pinned; regressions gate-fail, improvements pass).
- **UNCOMMITTED: Worker A's partial Wave-2 (S1.1+S1.2)** — stalled agent, work is real but
  UNVERIFIED. Tree diff: design_system.py (+190: Theme dataclass, get_theme/THEMES — confirmed
  present), professional_theme.py (rewritten, generate_stylesheet(theme)/apply_app_theme —
  confirmed present), theme.py (shim), compare_theme.py (gutted to shim, -574), base.py (-216:
  THEME_PRESETS/VizConfig token derivation, dead-code removal). NOT started: ui_single/window.py,
  ui_compare/window.py (call-site rewiring, on_home contracts, tooltip-caller updates,
  active-pane border, the two stylesheet-test updates).

## Resume plan (in order)

### Wave 2 — finish it (docs/redesign/DESIGN-wave2.md is authoritative)
1. VERIFY the partial work against the design before building on it: modules import cleanly;
   Theme fields/values match the design tables exactly; theme_for_settings maps
   "dark"/"high-contrast" (hyphen!) correctly; THEME_PRESETS keeps legacy keys and REBUILT style
   dicts (consumers base.py:565,929,1059-1062 still satisfied); generate_compare_stylesheet
   wrapper still importable. Fix drift; do not restart from scratch.
2. Complete Worker A's remainder: both window files per design §S1.2 (call sites, apply_theme
   contract, on_home + Home menu actions, #modeCard rules present in the sheet, compare selector
   migration list, active-pane border token) + update tests/test_compare_integration.py and
   tests/test_ui_components.py to token-based asserts.
3. Build Worker B scope per design §S1.3: app.py launcher home screen + ui_shared/marquee.py +
   ui_shared/app_icon.py (+ launcher tests, screenshot helper).
4. Gate + offscreen screenshots (launcher/Single/Compare × midnight/paper) → conductor review →
   commit Wave 2 → end-of-wave codex review → fold → commit.

### Wave 3 — docs/redesign/DESIGN-wave3.md (sidebar/toolbar/chips/inspector). One builder.
### Wave 4 — docs/redesign/DESIGN-wave4.md (compare restyle + hex sweep + close-out checklist).
### Phase 2 — docs/redesign/DESIGN-phase2-motion.md (two slices: motion, sound).
### Phases 3-6 — docs/redesign/PHASE3-6-SEEDS.md (pinned decisions; items marked FABLE-REVIEW
need a design pass — queue them for a Fable session rather than improvising).

## Environment facts (hard-won, do not rediscover)
- venv at .venv (Python + PyQt6 + dev tools installed). All Qt runs need QT_QPA_PLATFORM=offscreen
  headless. Full-suite single-process pytest segfaults/hangs by design of legacy tests — use
  scripts/gate.py.
- pre-commit runs ruff/black/mypy(strict) on staged files at commit time.
- QSettings theme literals: "dark" / "high-contrast" (hyphen). Never migrate stored values.
- codex CLI: `-m gpt-5.6-sol` workspace commands are BROKEN on this machine
  (/opt/homebrew/bin/codex-code-mode-host missing; text-only replies deceptively succeed — always
  probe with a command that actually runs something, e.g. "run git log -1 and echo it").
  Fallback that works: `-m gpt-5.5 -c model_reasoning_effort=xhigh`. Always `--sandbox read-only`
  for reviews, `< /dev/null`, output redirected to a file, and require a final machine-checkable
  verdict line.

## End-of-wave codex review template
codex exec --sandbox read-only -m gpt-5.5 -c model_reasoning_effort=xhigh \
  --cd /Users/jguida941/Clones/pysort-visualizer \
  "Adversarial CODE review of wave <N> on branch redesign-phase01: commits <range> (git diff
  <base>..HEAD plus untracked test files). INTENT: <one-paragraph summary + design doc path>.
  Attack correctness, missed call sites, test honesty, determinism. Number findings with
  file:line labeled REAL-BUG/RISK/NIT; end with exactly one line:
  'ADVERSARIAL-VERDICT: approve' or 'ADVERSARIAL-VERDICT: reject'." \
  < /dev/null > <scratch>/codex_wave<N>_review.txt 2>&1

## Conductor commit style
Conventional prefix (fix:/feat:/chore:/docs:), body explains what+why, note the gate result and
review status. Never stage src/sorting_viz.egg-info/*.
