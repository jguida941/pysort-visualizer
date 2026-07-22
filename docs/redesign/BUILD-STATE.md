# BUILD-STATE — redesign-phase01 conductor handoff
Read this FIRST when resuming the redesign build (any model, any session). Last updated by the
conductor session that shipped Wave 2 end-to-end (build + codex round + folds + doc errata).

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
- **Wave 2 SHIPPED**: `8aada0c` (S1.1 tokens + S1.2 single stylesheet owner + S1.3 launcher;
  conductor verified Worker A's partial and the S1.3 builder output, fixed hud_color drift and a
  stale-theme-on-Home-return bug). GATE: PASS; screenshots (launcher/Single/Compare × both
  themes) reviewed.
- **Wave 2 codex round 1 (gpt-5.5 xhigh): reject, 6 findings — ALL resolved**:
  `8e2166a` folded #1 (active-pane border retint on toggle, + regression test) and #6
  (screenshot helper now exits non-zero on any failed grab). `5353de3` folded #2 (bar_outline
  tokenized: VizConfig + THEME_PRESETS + canvas pen), #4 (test_stylesheet_selector_hooks_complete
  pins every migrated/contract selector in both themes), #5 (differential test: marquee
  interpreter mirrors base._apply_step array-for-array every step). #3 ("6 missing compare
  selectors") was factually wrong — verified 0 occurrences in the old QSS at af1d6b0; recorded as
  [ERRATA v3.1] in DESIGN-wave2.md. Full review text was scratch-only; the mapping above is the
  durable record.
- **Wave 2 codex round 2** (re-review of af1d6b0..HEAD incl. folds): reject, but it VERIFIED all
  round-1 folds work (bar_outline end-to-end by live probe, border retint on toggle, selector
  rebuttal re-checked itself). 4 findings, disposition:
  * FOLDED now: screenshot _grab checks QPixmap.save's bool (raises on False);
    _replace_visualizer restores the active-pane border on the fresh visualizer widget
    (+ test_active_pane_border_survives_visualizer_replacement).
  * QUEUED → Wave 3 §5 verify-at-integration: base.py legend never assigns self.legend_label
    (local `legend` ~779; PRE-EXISTING at af1d6b0:803/567) so _update_legend_text no-ops and
    legend colors don't retint. Wave 3 REPLACES that legend with canvas-card chips — at
    integration, verify the new chips retint on toggle; only if any legend-label path survives,
    fix the assignment then.
  * QUEUED → Wave 4 S1.6 sweep (NIT): app_icon.py gradient hexes (#2d7dd8/#6bb1ff — equal to
    MIDNIGHT.accent_active/accent_hover; design specified literals) and base.py:902's
    legend_fg fallback hex — classify/tokenize in the sweep.
  Wave 3's end-of-wave review is the next full re-attack; no third Wave-2-only round (user
  directive: one batched review per wave — round 2 was the fold-verification pass).

## Review protocol v2 (lightweight semantic-TDD adaptation — adopted 2026-07-21)
Source: the constellation's SOP census (review-convergence law + RED-first + discovery
engines), adapted to this repo's scale. Four rules:
1. **RED bank first.** tests/test_theme_invariants.py is the executable design-contract
   bank (no-stale-theme sweep incl. widget-replacement metamorphic case, single-owner
   app sheet, verbatim token tables, viz-cfg tracking, settings-literal discipline,
   hex-literal ratchet). Each wave EXTENDS the bank from its design contracts BEFORE
   building. Validated by attack-replay: the sweep fails on 8aada0c with exactly the
   round-1 border finding, and fails on HEAD with the round-2 legend finding.
2. **Pre-review gate.** Request a codex review only when: gate.py PASS + invariant bank
   green (strict-xfails only for tracked debt) + screenshot matrix exit 0. Review
   CLASSIFIES; the bank FINDS.
3. **Convergence law.** Reviews are artifact-bound (cite the commit range; renaming/
   editing bytes never resets the round count). After TWO reject/REVISE rounds on one
   wave, no third prose-only round — remaining findings convert to executable REDs in
   the bank and close through code+evidence. (Wave 2 closed exactly this way.)
4. **Executable debt.** Known bugs live as strict xfails in the bank — they MUST fail
   while the bug exists, and pytest ERRORS on XPASS so retirement is conscious. Never
   prose-only debt. Current tracked debt: test_suite_rich_text + test_compare_rich_text
   (the legend bug; Wave 3 §5 supersedes — at integration these XPASS-error and the
   markers are deleted).

## Resume plan (in order)

### Wave 3 — BUILT + INTEGRATED (conductor-verified). Open item: VR-1.
Builder delivered §1-§7 complete with 7 declared deviations, all accepted on review
(notably: toolbar via layout not addToolBar — viz is a QWidget embedded by compare;
"n²" is ASCII "n^2" in live AlgoInfo — design errata; new-chrome QSS is widget-level
token styling pending the W4 migration). Conductor verification: bank 15/15 with both
legend xfails XPASS-retired (legend bug FIXED by the chips), sidebar/timing/launcher
green, private_guard "regression" = cosmetic re-index (same 2 offenders, proven),
shortcuts ERROR pre-existing at HEAD, baseline regenerated (explicitly: re-index +
3 new files; hides nothing). Screenshot matrix clean; a dark FPS-cluster box seen ONLY
in the script run with real user QSettings — proven NOT reproducible (isolated grab,
exact-sequence replication, pixel sample all correct) → verify live at W4 close-out.
**VR-1 RESOLVED** (debugger lane, trace-proven): a PRE-EXISTING race exposed by W3
timing, not W3-introduced — `textChanged` fired on the programmatic `setText` in
`_restore_preferences`, arming the 1.5s auto-apply debounce whose `_set_array` landed
in run-3's post-finish window and zeroed the player. Fix: `textEdited` (user edits
only). 35/35 + 6/6 + 3/3 fresh-process green.
**W3 codex round 1: reject, 5 findings — ALL folded** (same commit): #1 toolbar
step-forward enable now includes dataset-present (parity with the lazy-priming
shortcut); #2 set_algorithm clears _benchmark_last_snapshot (stale-snapshot export
lie); #3 chips re-render on pane.logical_elapsed_updated (Time chip was one step
behind; also fixes scrub ordering); #4 finish-sweep timer tracked + cancelled on
reset/switch, negative-sentinel tick guarded (zombie "Array sorted!" killed);
#5 ui_single/window.py loads the registry at import (boot-crash parity with compare).
Four review-pins added to test_sidebar.py. Compare containment shipped in the same
fold (user reports): canvasCard inert in compare (triple-rectangle killed), legend
row single-mode-only, inspector tabs scroll instead of eliding to "Deta…", focus
border selector-scoped to the visualizer class (descendant-propagation double-border,
pre-existing). Launcher hero block optically centered for fullscreen (29f5b88).
HUD left/right asymmetry investigated: intentional (pane HUD hides while its Details
panel is open — window.py:532), no change.
**W3 codex round 2 (fold verification): reject with ONE finding, everything else
explicitly verified clean (textEdited safety, availability widening, chips lifecycle,
scoped border, containment, pin honesty-minus-one). The finding — streaming completion
double-fired _start_finish_animation (duplicate log + phantom benchmark snapshot
overwrite) — closed per convergence rule 3 as RED-then-fix: witnessed "finish fired 2x"
via a real StopIteration run, then single-ownership fix (Player._finish callback owns
the animation; _advance_step no longer calls it). Wave-3 review chain CLOSED (2 rounds
+ executable REDs; no round 3). Wave-4's end-of-wave review re-attacks everything.**
**Wave-4 design v2: §S1.7 USER-AUTHORED Primer polish added** (sidebar ActionList rows
replace the pills; one-primary button hierarchy; toolbar overflow/FPS-holder/Export-
chevron/canvas-floor fixes; 4 new list_* tokens; 5 pinned invariants incl. pixel
sweeps). FPS dark-holder is REAL on live displays (offscreen does not reproduce —
earlier artifact ruling corrected); verify S1.7 fixes LIVE, not just offscreen.
docs/redesign/DESIGN-wave3.md (sidebar/toolbar/chips/inspector); line refs verified at 5353de3.
Preserve the Wave-2 contracts through the rebuild: SuiteWindow keyword-only on_home +
Home-first menu action; apply_theme drives apply_app_theme(theme_for_settings(...)) then
propagates the legacy key.
**Integration checklist (conductor, in order):**
1. Diff-review the builder's report + tree against DESIGN-wave3 §1-§7 (builders are
   unverified until verified; check ownership boundary was respected).
2. Invariant bank on the final tree: the two legend strict-xfails MUST flip to
   XPASS-error → delete the markers (that IS the queued legend-finding verification).
   Add the Wave-3 structural pin (exactly ONE AlgorithmVisualizerBase under SuiteWindow)
   and extend the settings-discipline test with "single/selected_algo" +
   "single/hud_visible".
3. scripts/gate.py PASS (test_visualizer_replay flake → isolate 3x before believing).
4. Screenshot matrix both themes, exit 0; conductor eyeballs all six.
5. Commit; then ONE codex round (hash-bound range in the prompt, xhigh fallback
   command in the template below). Two-reject bar: findings → bank REDs, no round 3.
### Wave 4 — BUILT + INTEGRATED (conductor-verified). §S1.5+§S1.6+§S1.7 all landed:
Primer sidebar (pills extinct BY PIXEL TEST), one-primary hierarchy, toolbar
overflow/FPS/Export fixes, canvas floors, compare title/dialog restyle, hex sweep
COMPLETE (design_system.py is the sole color-literal owner — grep empty), Wave-3
widget QSS migrated into the global sheet (_apply_custom_styles deleted; sole
per-widget survivor = the compare focus border, test-pinned). New
tests/test_sidebar_spec.py (11) pins the user-authored spec incl. pixel sweeps.
Baseline regenerated (private_guard re-index, same 2 offenders proven).
**WAVE 4 CLOSED** (both codex rounds done per the convergence law; all findings
folded or pinned). S1.8-S1.10 polish landed through the designer-led RED-bank
process (tests/test_polish_spec.py, 19 pins incl. 5 Qt-doc-caveat pins from the
official-docs audit): token-painted theme-adaptive transport glyphs (standardIcon
identity pin RETIRED by designer supersession — platform pixmaps are theme-blind),
flat transport chrome, Export/Benchmark in the data row, elastic FPS + 980x640
window floor, heading-height ruling made executable, credit line + staggered card
entrance (seeded-0.0 + parented-group caveats), marquee 90ms/2000ms. Amended
ruling: setGraphicsEffect(None)-on-finish is IMPOSSIBLE (C++-deletes the effect,
builder-proven) — effects rest installed at 1.0. User live-confirmed the toolbar
dark boxes dead; remaining LIVE-CHECK: glyph contrast both themes, card stagger
feel, extension chevron at extreme-narrow.
**NEXT: Phase 2 (DESIGN-phase2-motion.md) via the same process — conductor runs
the official-Qt-docs audit of that design's mechanisms (QTimer/paint loop,
QSoundEffect for S2.B) and authors the RED bank BEFORE any builder dispatch.**

## Session close-out 2026-07-22 ~00:50 (resume here)
- Landed tonight after Wave-4 close: 2812801 (Ctrl+C excepthook passthrough — ^C is
  not a crash, no log/modal; pin hung-then-green) and the QSlider transparency fix
  (compare FPS slider painted an opaque bg box — same cascade disease as the toolbar
  boxes, pixel-witnessed at 78%, pinned <10% budget, cured by a global
  QSlider{background:transparent} rule).
- IN FLIGHT at close: the Phase-2 official-docs audit agent (QTimer accuracy,
  update() coalescing, QPainter/gradients, QEasingCurve OutBack, QSoundEffect
  incl. the panning question, QElapsedTimer, hand-rolled-easing vs Animation
  Framework). Its report -> conductor folds caveats into DESIGN-phase2-motion,
  surfaces the taste numbers to the user, authors the Phase-2 RED bank, THEN
  dispatches the mechanical builder. Do not build Phase 2 without that chain.
- USER LIVE-CHECKS still open: transport glyph contrast both themes; card-entrance
  stagger feel; compare slider box confirmed-dead on a real display; extension
  chevron at extreme-narrow. Taste numbers open to veto: credit 600/400/8,
  marquee 90/2000, card 450/150/120/10, op_shift orange.
- Everything committed AND pushed to origin/redesign-phase01. Merge to main only
  on the user's say-so.
### Phase 2 — docs/redesign/DESIGN-phase2-motion.md (two slices: motion, sound). Its
"1px outline pen bar_outline (keep)" assumption is now true.
### Phases 3-6 — docs/redesign/PHASE3-6-SEEDS.md (pinned decisions; items marked FABLE-REVIEW
need a design pass — queue them for a Fable session rather than improvising).

## Environment facts (hard-won, do not rediscover)
- venv at .venv (Python + PyQt6 + dev tools installed). All Qt runs need QT_QPA_PLATFORM=offscreen
  headless. Full-suite single-process pytest segfaults/hangs by design of legacy tests — use
  scripts/gate.py.
- **Gate flake**: tests/test_visualizer_replay.py is wall-clock (QTest.qWait budget) and flakes
  ~50% under gate.py's PARALLEL subprocess pool while passing 100% in isolation. If the gate
  reports it PASS->FAIL, re-run that file alone (3x) before treating it as a regression. Never
  edit the baseline for it.
- .pre-commit-config.yaml exists (ruff/black/mypy) but the git hook is NOT installed — run tools
  manually. Lint/type policy: no-NEW-failures vs HEAD, measured by diffing normalized tool output
  against a detached HEAD worktree; pre-existing baseline errors (ruff SIM105/F841/QGridLayout in
  ui_compare, 2 black spots, ~19 mypy signatures) stay untouched — several are re-consumed by
  later waves (INFO/REGISTRY→W3, QGridLayout→P4).
- QSettings theme literals: "dark" / "high-contrast" (hyphen). Never migrate stored values.
  In tests/smokes that write settings: snapshot & restore ui/theme (see test_launcher.py's
  clean_settings fixture) — never clobber the user's stored prefs.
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
