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

## S1.8 — Post-review polish patch (USER-reported live artifacts + codex W4-r1 folds)

### S1.8a Toolbar architecture (kills the live dark boxes AND the Benchmark weirdness)
Root cause class: plain QWidget children inside the QToolBar paint the global
`QWidget { background: bg }` rule on REAL displays (offscreen never reproduces it —
that is why it survived two fixes). Structural fix, not another spot rule:
1. Global sheet gains `QToolBar QWidget { background: transparent; }` (type-scoped —
   covers fpsHolder, the stretch spacer, and any Qt-internal wrapper). fpsHolder's ID
   rule may stay but is no longer load-bearing.
2. RELOCATE "Export ▾" and "Benchmark" OUT of the toolbar into the data row, right of
   Generate (neutral button styling; Generate remains the sole primary). The toolbar
   keeps transport | FPS | Show values | HUD only — it fits at every sane width, so
   the overflow extension becomes a rare fallback instead of default behavior at
   1280px. The styled extension stays for extreme-narrow cases.
3. The stretch spacer: exactly one QWidget, objectName "toolbarSpacer", sizePolicy
   (Expanding, Preferred), covered by the type-scoped transparent rule — invisible at
   every width (the "huge empty dark box" between HUD and Export was this spacer
   painting bg). No builder discretion: this exact construction.

### S1.8b Iconography — professional, deterministic, no emoji-font substitution
(All decisions RESOLVED by the designer; API names verified against the installed
PyQt6 by introspection — nothing left to builder judgment.)
1. Transport action → icon mapping (QStyle.standardIcon, exact enums):
   act_to_start→SP_MediaSkipBackward, act_step_back→SP_MediaSeekBackward,
   act_play→SP_MediaPlay (and SP_MediaPause while running — swap in
   _update_ui_state where the text swap lives today), act_step_fwd→
   SP_MediaSeekForward, act_to_end→SP_MediaSkipForward. Actions become icon-only:
   setText("") on all five; tooltips keep the words+shortcuts; iconSize 16 stays.
2. Compare "Details" toggle: TEXT-ONLY flat toggle — icon removed entirely (ruling).
3. Launcher ModeCard glyphs (▦ ⇄) and the ◐ theme toggle: QPainter-drawn token
   pixmaps (technique of app_icon.py), 2x pixmap with setDevicePixelRatio(2),
   logical 22px, color text_secondary: card 1 = three vertical bars (widths 4px,
   heights 10/16/22, gaps 3); card 2 = two horizontal arrows (top pointing right,
   bottom pointing left, 3px shafts); theme toggle = 20px circle, left half filled,
   1.5px outline. No emoji/font glyphs anywhere in chrome.
4. Export stays text "Export ▾".

### S1.8c codex W4-r1 folds
1. REAL-BUG: compare "Show values" QCheckBox still renders a solid-accent checked
   indicator. RULING: convert it to a checkable QToolButton (QAbstractButton
   setCheckable — documented) with text "Show values", objectName
   "show_values_toggle" — the existing QToolButton:checked rule (surface_raised +
   accent border + accent text) then applies with zero new QSS, and the control
   vocabulary matches single mode. Signal rewires toggled→ the same slot the
   checkbox used; QSettings behavior unchanged. (Rationale over indicator-restyle:
   QSS check-glyph styling needs an image asset; the conversion needs none.)
2. RISK: test_sidebar_spec's one-primary invariant must pixel/state-check the actual
   named toggles (single Show values / HUD / Play checked, compare Show values,
   Details checked) asserting zero solid-accent fills; counting QPushButtons alone
   let finding 1 through.
3. RISK→RULING: category headings are HEADINGS, not rows — exempt from the 40px row
   rule by design (Primer group headers are shorter). Pin it intentionally:
   HEADING_HEIGHT = 26 constant on the delegate + explicit test, so the height is a
   decision, not an accident.

### S1.8d Marquee (design ruling)
Stays monochrome accent (hero restraint; op-colors would make the landing noisy).
Micro-refinement only: active alpha 1.0, idle 0.35.

LIVE-CHECK required for S1.8a (offscreen cannot prove it): user verifies no dark
boxes on a real display after the patch.

## S1.9 — Launcher pacing + developer credit (USER-AUTHORED, same invariant process)

### S1.9a Marquee pacing
The hero animation reads too fast. _TICK_MS 50 → 90, _HOLD_MS 1500 → 2000 (calmer,
still alive). Constants pinned by test. (S1.8d alphas unchanged: active 1.0, idle 0.35.)

### S1.9b Developer credit with entrance animation (the PyQt6-documented way)
- New line directly UNDER the marquee, centered: "Developed by " (text_secondary) +
  "Justin Guida" (semibold, theme.op_shift — the orange family already themed both
  ways: #fb923c midnight / #bc4c00 paper; NO new tokens, no hex outside design_system).
- Entrance: QGraphicsOpacityEffect + QPropertyAnimation per Qt docs — parallel group
  of opacity 0→1 and an 8px upward slide, duration 600ms, QEasingCurve.OutCubic,
  started single-shot 400ms after first show. Runs ONCE per launch (never loops);
  after it finishes the effect rests at opacity 1.0 and the animation object is
  released. Theme toggle re-resolves the colors live (the bank sweep must stay green).
- Exposed constants for the pins: CREDIT_TEXT, CREDIT_ANIM_MS=600, CREDIT_DELAY_MS=400,
  CREDIT_RISE_PX=8.
- QT-DOC CAVEATS FOLDED (audit 2026-07-21, doc.qt.io citations in the audit report):
  (1) QGraphicsOpacityEffect defaults to opacity 0.7 — the effect MUST be seeded to
  0.0 at install, before the delayed start (else the credit flashes at 70% for
  400ms). (2) "A QPropertyAnimation should always have a parent that controls its
  lifespan" (animation-overview, Object ownership) — the QParallelAnimationGroup is
  stored as self._credit_anim, parented to self._credit_label (PyQt GC would
  otherwise silently kill the entrance); note start() defaults to KeepWhenStopped,
  which is what we want since the group is parent-owned. (3) qtoolbar.html: off a
  QMainWindow, addWidget items vanish from the overflow popup — RULING: every
  load-bearing toolbar control is a plain QAction (pinned); the FPS QWidgetAction is
  exempt (a slider in an overflow popup is useless; documented limitation accepted).
  (4) Flagged unresolved (audit B6): the setGraphicsEffect ownership sentence was
  not retrievable this session — do not re-install/swap the effect on theme change
  (colors re-resolve via text, never via effect swap).
### S1.9c Footer tuck
Theme toggle ◐ (now the S1.8b painted icon) + version label move tight into the
bottom-RIGHT corner (small, low-profile); "Resume last session" stays bottom-left.
Nothing sits under the credit line.
### S1.9 invariants (extend tests/test_sidebar_spec.py or test_launcher.py)
1. Marquee _TICK_MS==90, _HOLD_MS==2000.
2. Credit text exact; name segment color == theme.op_shift in BOTH themes (no hex).
3. Animation pins: CREDIT_ANIM_MS==600, delay 400, rise 8; 2s after show the opacity
   effect is 1.0 and no credit animation is Running (once-only proof).
4. Footer: toggle+version x-positions in the right 20% of the window at 900px width.

## S1.10 — Toolbar icon repaint + responsive sizing + card entrance (USER-reported)

### S1.10a Transport icons: token-painted, flat chrome (supersedes the S1.8b-1 bake)
Live finding: macOS standardIcon pixmaps are platform-styled DARK glyphs — the audit's
D2 note ("the enum guarantees semantics, not pixels") realized. RULINGS:
1. The five transport glyphs are QPainter-drawn token pixmaps (the proven launcher
   technique, DPR-2, logical 16px): skip-back |◀◀, seek-back ◀◀, play ▶ / pause ▮▮,
   seek-fwd ▶▶, skip-fwd ▶▶|; glyph color theme.text (regenerated on apply_theme so
   both themes read bright-on-dark / dark-on-light). Semantics unchanged from the
   SP_Media mapping; only the pixels are ours now.
2. Flat icon-button chrome (global sheet): toolbar icon-only QToolButtons render
   background transparent + border transparent at rest; hover = surface_raised fill;
   pressed/checked keep the existing accent treatment. The outlined-pill box around
   16px glyphs is retired.
### S1.10b Responsive toolbar + minimum window
1. SuiteWindow.setMinimumSize(980, 640) — resizable above, never below usable.
2. FPS slider elastic: sizePolicy Expanding, minimumWidth 120, maximumWidth 240 —
   the row breathes with the window instead of leaving dead right-side space.
### S1.10c Launcher card entrance (taste numbers, doc-silent, user-vetoable)
ModeCards enter like the credit: per-card QGraphicsOpacityEffect (seeded 0.0 — the
0.7-default caveat) + QParallelAnimationGroup (opacity 0→1 + CARD_RISE_PX up), parented
to its card, stored in self._card_anims (GC caveat), OutCubic; CARD_ANIM_MS=450,
CARD_DELAY_MS=150, CARD_STAGGER_MS=120 (card 2 starts 120ms after card 1), once per
launch via the same showEvent guard as the credit. Constants exposed for pins.
AMENDED RULING (builder STOP, empirically proven): setGraphicsEffect(None) on finish
C++-DELETES the effect (a later .opacity() read raises RuntimeError), so the opacity
effect STAYS installed at rest 1.0 (the proven credit pattern — visually inert); the
ModeCard hover shadow reclaims the single effect slot lazily on first hover. Also:
the S1.8b-1 standardIcon identity pin is RETIRED (superseded by the token-glyph pin;
platform pixmaps are theme-blind — audit D2, live-confirmed).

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
