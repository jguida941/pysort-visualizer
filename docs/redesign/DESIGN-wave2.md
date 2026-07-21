# DESIGN — Wave 2 (v3.1, codex DESIGN-VERDICT: approve): tokens, single stylesheet owner, launcher
Fable-authored; folds all rulings from codex rounds 1-3. Branch redesign-phase01.
STATUS: SHIPPED (8aada0c + review folds 8e2166a, 5353de3). v3.1 = two post-review errata folded
below, marked [ERRATA v3.1]; the design is otherwise unchanged and remains authoritative history.

## File ownership (hard boundary)
- **Worker A (S1.1+S1.2)** owns ALL existing files: src/app/ui_shared/{design_system.py,
  professional_theme.py, theme.py}, src/app/ui_compare/{compare_theme.py, window.py, flip_card.py},
  src/app/ui_single/window.py, src/app/core/base.py (theming parts only), plus updates to
  tests/test_compare_integration.py + tests/test_ui_components.py. Includes the Home-action hooks
  and the #modeCard QSS rules.
- **Worker B (S1.3)** owns ONLY: src/app/app.py + NEW src/app/ui_shared/marquee.py + NEW
  src/app/ui_shared/app_icon.py + launcher tests + a screenshot helper script.
- **Pinned cross-worker contracts** (A implements, B consumes):
  1. `get_theme(name: str) -> Theme`, `THEMES`, and `theme_for_settings(value: str) -> Theme` in
     design_system.py (theme names "midnight"/"paper").
  2. `apply_app_theme(app: QApplication, theme: Theme) -> None` in professional_theme.py — the
     ONLY QApplication.setStyleSheet call site in the codebase.
  3. `SuiteWindow(..., on_home: Callable[[], None] | None = None)` and
     `CompareWindow(..., on_home: Callable[[], None] | None = None)` — keyword-only, default None.
     When set, window shows a "Home" action as the FIRST item of its existing menu; the action
     calls on_home() then self.close().
  4. Global QSS contains: `QFrame#modeCard { background: <surface>; border: 1px solid <border>;
     border-radius: <radius_card>px; }` and `QFrame#modeCard[hover="true"] { border: 1px solid
     <accent>; background: <surface_raised>; }`.

## S1.1 — Theme tokens (design_system.py)

Flat frozen dataclass, prefix-namespaced (RULING: stay flat; future domains add prefixed fields —
chart_*, code_* — when their phase arrives).

```python
@dataclass(frozen=True)
class Theme:
    name: str; is_dark: bool
    bg: str; surface: str; surface_raised: str
    border: str; border_subtle: str; border_strong: str
    text: str; text_secondary: str; text_muted: str; text_inverse: str
    accent: str; accent_hover: str; accent_active: str
    success: str; warning: str; danger: str
    viz_bg: str; bar: str; bar_outline: str
    op_compare: str; op_swap: str; op_pivot: str; op_merge: str
    op_key: str; op_shift: str; op_confirm: str
    hud_text: str
    radius_control: int = 6; radius_card: int = 10
```

MIDNIGHT: bg #0d1117, surface #161b22, surface_raised #1c2330, border #2d3648,
border_subtle #232b3a, border_strong #3d4a63, text #e6edf3, text_secondary #9aa7b8,
text_muted #6b7689, text_inverse #0d1117, accent #4a9eff, accent_hover #6bb1ff,
accent_active #2d7dd8, success #3fb950, warning #d29922, danger #f85149, viz_bg #0d1117,
bar #4a9eff, bar_outline #0d0f14, op_compare #fbbf24, op_swap #f87171, op_pivot #4ade80,
op_merge #a78bfa, op_key #06b6d4, op_shift #fb923c, op_confirm #34d399, hud_text #e6edf3.

PAPER: bg #f6f8fa, surface #ffffff, surface_raised #eef1f5, border #d0d7de,
border_subtle #e3e8ee, border_strong #afb8c1, text #1f2328, text_secondary #57606a,
text_muted #8b949e, text_inverse #ffffff, accent #0969da, accent_hover #218bff,
accent_active #0550ae, success #1a7f37, warning #9a6700, danger #cf222e, viz_bg #ffffff,
bar #0969da, bar_outline #d0d7de, op_compare #bf8700, op_swap #cf222e, op_pivot #1a7f37,
op_merge #8250df, op_key #0598bc, op_shift #bc4c00, op_confirm #1a7f37, hud_text #1f2328.

Radius 6 (controls) / 10 (cards) is the INTENTIONAL new visual language (supersedes 4px).
Keep COLORS/SPACING/DIMENSIONS/FONTS module globals working (COLORS re-pointed at MIDNIGHT);
SHADOWS/ANIMATIONS/Z_INDEX/BREAKPOINTS marked reserved, not deleted.

## S1.2 — One stylesheet owner (Worker A)

**Theme-name boundary (CRITICAL):** QSettings ui/theme stored literals are `"dark"` and
`"high-contrast"` (hyphen!) — ui_single/window.py:47-50,79,131, ui_compare/window.py:1023-1027,
1046, base.py:107-176. Stored values DO NOT change. `theme_for_settings` maps "dark"→midnight,
"high-contrast"→paper, unknown→midnight. `THEME_PRESETS` KEEPS legacy keys "dark"/"high-contrast"
so `AlgorithmVisualizerBase.apply_theme()` is unchanged at its boundary; windows keep passing
legacy keys to visualizers.

- `generate_stylesheet(theme: Theme) -> str`: fully token-parameterized (no hardcoded hex).
  Preserve selector hooks #primary, #icon_button, #caption, #heading, #legend, #narrationLabel.
  ADD: QToolTip rules, QTabWidget/QTabBar rules (tabs exist until Wave 3), QDialog/QMessageBox/
  QFileDialog rules (compare uses NON-NATIVE dialogs — window.py:955-963 — they inherit the app
  sheet), #modeCard rules, and the compare selectors per this DETERMINISTIC rule: every objectName
  selector in compare_theme's old QSS whose widget lives in ui_compare/window.py migrates
  verbatim-tokenized. [ERRATA v3.1] The verified-complete list (from the old QSS at af1d6b0) is:
  #compare_root, #compare_card, #controls_container, #control_label, #compare_hint,
  #compare_pane_title, #dataset_card, #transport_card, #compare_pane_container, #generate_button,
  #transport_button. The v3 list also named #algo_selector, #array_input, #preset_selector,
  #seed_input, #control_checkbox, #details_toggle — those objectNames exist on widgets but had NO
  rules in the old QSS (0 occurrences), so per the deterministic rule there is nothing to migrate;
  they inherit the unified generic type styling until Wave 4 S1.5. #compare_pane_status /
  #compare_status had old rules but are set on no widget → dropped (dead selectors).
  #algorithm_details_card / #detail_heading / #detail_subheading are flip_card-only → RETIRED from
  the global sheet (FlipCard is un-instantiated dead code; keeps file-local styling until Phase 4).
  tests/test_ui_components.py::test_stylesheet_selector_hooks_complete pins this exact contract.
- **`apply_compare_theme`** (old compare_theme.py:562, called ui_compare/window.py:1004) → inert
  no-op shim (kept exported); `CompareView.apply_theme` DROPS widget-level setStyleSheet entirely.
- **Child-window toggle contract:** `SuiteWindow.apply_theme` (~ui_single/window.py:77) and
  `CompareWindow.apply_theme` (~ui_compare/window.py:1044) MUST first call
  `apply_app_theme(QApplication.instance(), theme_for_settings(new_value))`, THEN propagate the
  legacy key to visualizers as today.
- `apply_global_tooltip_theme()` → inert shim; callers updated: ui_single/window.py:80,
  ui_compare/window.py:1047 (A), app.py:79 (B deletes).
- No-arg generate_stylesheet() call sites removed/updated: ui_single/window.py:42,
  core/base.py:880 (per-viz re-application ~872-874 removed), ui_compare/window.py:962 (dialog
  styling removed — inherits app sheet), ui_compare/window.py:999, compare_theme.py:565.
- compare_theme.py → thin shim: `from ..ui_shared.professional_theme import ...`; KEEP
  `generate_compare_stylesheet()` alive as a wrapper (tests import it:
  test_compare_integration.py:187-200, test_ui_components.py:92-117). Worker A UPDATES those tests
  to assert against design_system tokens (not hex literals).
- **THEME_PRESETS `style` dicts are LIVE** (consumers base.py:565, 929, 1059-1062): REBUILD from
  tokens (card_bg→surface, widget_fg→text, legend_fg→text_secondary; keep every consumed key,
  drop only zero-consumer keys). `_apply_stylesheet_disabled` (true dead code) deleted.
  VizConfig defaults + metadata_view inline style (base.py:786) derive from tokens;
  hud_color→theme.hud_text. Active-pane border (window.py:1102-1106) → theme.accent, no hex,
  and [ERRATA v3.1] CompareWindow.apply_theme re-runs _update_focus_indicator so the border
  retints immediately on toggle. [ERRATA v3.1] VizConfig ALSO carries bar_outline (from
  Theme.bar_outline), THEME_PRESETS cfg dicts re-tint it per theme, and the canvas outline pen
  draws cfg.bar_outline — folded from the Wave-2 codex round (was a pre-existing hardcoded
  #0d0f14 that Phase 2 "keep" language assumed already existed).

## S1.3 — Launcher home screen (Worker B; app.py + new files only)

Window: LauncherWindow(QMainWindow), min 900x620, content column max-width ~760, margins
48/40/48/28, spacing 24.
1. SortingMarquee (ui_shared/marquee.py): QWidget fixed height 120; ~40 values seeded
   random.Random(7); thin bars, theme.accent 40% alpha (active indices 85%). QTimer 50ms drives an
   insertion-sort step generator (use the registry's insertion generator directly — no
   AlgorithmVisualizerBase). On sorted: hold 1500ms, reshuffle, loop. Stop timer in hideEvent,
   restart in showEvent. `set_theme(theme)` re-colors live.
2. Title QLabel #heading "Sorting Algorithm Visualizer"; subtitle (text_secondary): "A
   deterministic, step-accurate playground for exploring classic sorting algorithms."
3. Two ModeCard(QFrame#modeCard) ~300x190: glyph (▦ / ⇄, 28px), title 16px semibold ("Single
   Explorer" / "Compare Lab"), 2-line description (text_secondary): Single "Step through 13
   algorithms with narration, scrubbing, and exports." / Compare "Race two algorithms side by side
   on identical data."; bottom-right "Open →" (text_muted). Hover: dynamic property hover=true +
   unpolish/polish + QGraphicsDropShadowEffect (blur 24, black 35%, dy 4) on hover only. Cards
   focusable; Enter/Space activate; mouseReleaseEvent launches.
4. Footer: "Resume last session" flat button — visible iff QSettings has `viz/last_input` or
   `viz/preset`; just launches Single (self-restores). Right: theme toggle QToolButton (◐) writing
   the EXISTING key/literals then apply_app_theme + marquee.set_theme + repolish; version label.
Launch: _open_child HIDES launcher; children get on_home=show-launcher callback (contract 3).
main(): app.setWindowIcon(build_app_icon()); apply_app_theme(app, theme_for_settings(stored));
delete both inline QSS blocks (app.py:81-113, 135-149).
App icon (ui_shared/app_icon.py): build_app_icon() -> QIcon — 256px transparent QPixmap, 5
rounded-top ascending bars, gradient #2d7dd8→#6bb1ff, 12px gaps.

## Gates
python scripts/gate.py → GATE: PASS (no new failures vs baseline; the compare_integration /
ui_components stylesheet failures SHOULD flip to passing with the test updates — improvements
pass). ruff + mypy (strict) on touched files. Offscreen boot smoke: construct LauncherWindow,
SuiteWindow(on_home=...), CompareWindow(on_home=...), toggle both theme values, exit 0.
Screenshots: launcher + Single + Compare in BOTH themes (offscreen grab()) for conductor review.
