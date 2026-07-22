# DESIGN — Phase 2: Motion & feel (canvas animation, op effects, color modes, sound)
Fable-authored, worker-ready. Prereq: Phase 1 (Waves 2-4) committed. Two independent slices:
S2.A canvas motion (base.py canvas region only) and S2.B sound (new module + toolbar hook).

## QT-DOCS AUDIT RULINGS (2026-07-22, official doc.qt.io citations in the audit report;
## these BIND the build — fold into the RED bank before any builder dispatch)
1. PANNING IS IMPOSSIBLE with QSoundEffect (full documented API surface has no
   pan/balance/channel member) — the S2.B "pan if cheap" clause RESOLVES TO SKIP,
   by documentation, not by choice. QAudioSink is the only pan-capable path and is
   NOT adopted (trades away the documented low-latency feedback-sound fit).
2. The 16ms view timer gets Qt.TimerType.PreciseTimer (default Coarse allows 5%
   early-wake slack + busy-system lateness); regardless, TICK COUNT AND SPACING ARE
   NON-DETERMINISTIC (documented overrun coalescing: multiple expired timeouts emit
   ONCE) — no logic may depend on tick counts or 16ms spacing; step advancement
   never waits on display convergence.
3. All decay/slide/pulse timing reads a MONOTONIC clock (QElapsedTimer — documented
   steady_clock since 6.6 — or time.monotonic()); wall-clock sources forbidden.
4. Canvas refresh uses update() (documented coalescing: several calls -> one
   paintEvent), never repaint(); tests must never assert paints-per-tick — only
   settled state and timer-stopped-after-pause.
5. Determinism pins: settled display state == snap-mode display state BIT-FOR-BIT
   (the exponential approach converges to the same targets snap sets directly);
   the model's arrays/metrics/step counts are identical anim-on vs snap (the
   design's existing proof test); the view is non-deterministic in TIMING by
   design, never in destination.
6. QSoundEffect loads ASYNC (Status Loading->Ready): warm the pool after setSource
   and gate first play on isLoaded()/Ready or early blips silently drop; the
   platform may cap simultaneous voices — the 30ms drop-never-queue throttle is the
   documented-safe degrade and must be pinned as drop-not-queue (audio can never
   backpressure the step loop; sonifier hook stays strictly downstream of the
   display hook, never in the model).
7. The confirm-wave overshoot stays hand-rolled at 1.06 peak; if ever refactored
   onto QEasingCurve.OutBack, setOvershoot must be tuned (~6%) — the documented
   default 1.70158 produces 10%, not 6%.
8. darker(130) is documented HSV V-division (safe integer factor); verify gradient
   contrast survives at minimum bar values in color-by-value mode.
9. Hand-rolled per-tick easing vs QVariantAnimation: documented alternative exists
   (D-1 in the audit); the hand-rolled single-timer attractor is RETAINED (fits
   N-bar arrays + only-while-diverged + snap gating the framework lacks).
Taste numbers (all confirmed doc-silent, awaiting the user's veto pass): 16ms tick,
0.35 factor, 0.5px snap, 180ms/0.8x slide, 120ms brighten, 240ms settle, 1.06 peak,
150ms pulse, 30 steps/s + n>96 thresholds, 30ms throttle, 8-voice pool, tone table,
hue ramp, tint mixes.
HARD INVARIANT for everything here: the STEP MODEL STAYS UNTOUCHED — animation and audio are pure
view/effects layers. A determinism test must prove arrays/metrics/step counts are identical with
animation on vs off.

## S2.A — Canvas motion (src/app/core/base.py, VisualizationCanvas)

### Architecture
- Canvas gains a view-state layer: `_display_h: list[float]` (bar heights in px) and
  `_display_x: list[float]` (bar left edges in px), plus `_anim_timer: QTimer` at 16ms that runs
  ONLY while any display value differs from target (start on divergence, stop when settled —
  never free-runs).
- Targets are computed exactly as today from the model array; paintEvent draws from display values.
- Height easing: exponential approach `h += (target - h) * 0.35` per tick; snap when |d| < 0.5px.
- Swap slide: when a swap step applies, capture the two bars' current x, animate both display_x to
  the exchanged slots with ease-in-out cubic over `min(180ms, 0.8 * step_interval_ms)`; other bars
  never move in x. While a slide is active the two bars draw ON TOP (paint last).
- Resize/regenerate/seek: display arrays reset to targets instantly (no tween across seeks —
  scrubbing must feel instant).

### Auto-degrade (non-negotiable)
`snap_mode = (effective_steps_per_sec > 30) or (n > 96)` re-evaluated on FPS/dataset change; in
snap mode the timer is bypassed and display values are set to targets directly (today's behavior).
This keeps 60fps races and large-n runs honest.

### Draw upgrades
- Antialiasing ON for bars. Bar fill = vertical QLinearGradient(color → color.darker(130));
  rounded top corners 2px (QPainterPath), 1px outline pen bar_outline (keep).
- Sorted-region tint: indices confirmed by the finish sweep draw with op_confirm at 85% then
  settle to a `mix(bar, op_confirm, 35%)` steady tint.
- Op effects (all decay-based, no extra timers — decay computed from a per-effect start timestamp
  checked during anim ticks):
  * compare: both bars brighten 1.25× fading over 120ms.
  * swap: the slide itself + brief 1.15× brighten.
  * pivot: persistent 2px outline in op_pivot + a small ▼ marker centered above the bar.
  * merge_mark: 2px bracket line UNDER the range [lo,hi] in op_merge while the range is active.
  * key: floating value chip above the bar (surface_raised pill, op_key border).
  * confirm wave: on finish sweep, each bar overshoots height ×1.06 then settles over 240ms
    (ease-out back), left → right.
- HUD overlay: unchanged (off by default since Wave 3).

### Color-by-value mode (View menu toggle, QSettings "viz/color_mode" = "op" | "value")
"value": hue ramp 210°→330°→30° mapped over (v - min)/(max - min) (blue→magenta→orange), 70%
saturation, value 90% (midnight) / 60% lightness-equivalent (paper). Op highlights still override
momentarily. "op" = today's semantics. Legend chips adapt (value mode shows a mini gradient strip).

### Stat-chip pulse
On chip value change: set dynamic property pulse=true, unpolish/polish, single-shot 150ms revert.
QSS: `[pulse="true"] { color: <accent_hover>; border-color: <accent>; }`.

## S2.B — Sound / audiolization (NEW src/app/ui_shared/sonifier.py)

- Pre-generate 32 mono 16-bit WAVs at first use (stdlib `wave` + math.sin) into
  platformdirs cache dir (fallback: repo ./.cache/tones/): 60ms sine bursts, 5ms linear
  attack/release to kill clicks, frequencies pentatonic-quantized over 220-880 Hz (index 0-31).
- `class Sonifier: set_enabled(bool); note_for(value, lo, hi, kind)` — kind "compare" plays the
  value-mapped tone at volume 0.15; "swap" plays value tone + a +7 semitone second burst at 0.2;
  "finish" plays an ascending 4-note arpeggio. Playback via QSoundEffect pool (8 instances,
  round-robin). THROTTLE: at most one trigger per 30ms, drop excess (never queue).
- Hook: single call site where steps are applied for display (same hook as chips) — NOT in the
  model. Toolbar toggle action (🔊, checkable, default OFF), persists "viz/sound_enabled".
- Compare mode: left pane pans -0.4, right +0.4 if QSoundEffect supports it cheaply; else skip
  panning (note in report).

## Gates
- Determinism proof test: run bubble+counting n=32 seed 42 with animation forced on vs snap mode —
  final arrays, comparisons/swaps/writes, step counts identical.
- Perf smoke: n=64 @ 60fps offscreen for 300 steps — no timer pileup (anim timer stops at settle;
  assert not active 500ms after pause).
- scripts/gate.py PASS; ruff; mypy strict. Sound module unit-tested for wav generation +
  throttle logic (no audio device needed — assert QSoundEffect setSource calls).
- Screenshot pair (midnight/paper) + a 3-second offscreen GIF export for conductor review.
