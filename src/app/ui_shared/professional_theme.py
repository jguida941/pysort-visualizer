"""Unified application stylesheet generator for PySort Visualizer.

This module owns the single QApplication-level stylesheet. ``apply_app_theme``
is the ONLY place in the codebase that calls ``QApplication.setStyleSheet``;
every window and dialog inherits from it.

Compare-mode role mapping (folded here from the retired compare_theme palette):

    bg_card        -> Theme.surface
    bg_elevated    -> Theme.surface_raised
    text_tertiary  -> Theme.text_muted
    divider        -> Theme.border_subtle
    text_inverse   -> Theme.text_inverse
    accent_hover   -> Theme.accent_hover

Any remaining compare role maps to the nearest Theme field.
"""

from __future__ import annotations

from typing import cast

from PyQt6.QtWidgets import QApplication

from .design_system import DIMENSIONS, FONTS, SPACING, Theme


def generate_stylesheet(theme: Theme) -> str:
    """Generate the complete application stylesheet from a ``Theme``.

    Fully parameterised from theme tokens - no hardcoded hex. Preserves the
    single-mode selector hooks (#primary, #icon_button, #caption, #heading,
    #legend, #narrationLabel), the compare-mode object-name selectors migrated
    from compare_theme.py, and the launcher #modeCard contract.
    """
    toolbar_h = DIMENSIONS["toolbar_height"]
    button_h = DIMENSIONS["button_height"]
    input_h = DIMENSIONS["input_height"]
    statusbar_h = DIMENSIONS["statusbar_height"]
    scrollbar_w = DIMENSIONS["scrollbar_width"]
    radius = theme.radius_control
    radius_card = theme.radius_card

    xs = SPACING["xs"]
    sm = SPACING["sm"]
    md = SPACING["md"]

    sans = FONTS["family"]["sans"]
    mono = FONTS["family"]["mono"]
    fs_xs = FONTS["size"]["xs"]
    fs_sm = FONTS["size"]["sm"]
    fs_md = FONTS["size"]["md"]
    fs_lg = FONTS["size"]["lg"]
    # cast keeps this new extraction mypy-clean (FONTS is inferred as
    # dict[str, object]); the sibling lines above carry the pre-existing
    # object-index baseline signature and are intentionally left untouched.
    fs_xl = cast("dict[str, int]", FONTS["size"])["xl"]
    fw_medium = FONTS["weight"]["medium"]
    fw_semibold = FONTS["weight"]["semibold"]

    return f"""
    /* ===================================================================
       GLOBAL
       =================================================================== */
    QWidget {{
        color: {theme.text};
        background-color: {theme.bg};
        font-family: {sans};
        font-size: {fs_md}px;
    }}

    QToolTip {{
        color: {theme.text};
        background: {theme.surface_raised};
        border: 1px solid {theme.accent};
        padding: 4px 8px;
    }}

    /* ===================================================================
       TOOLBAR
       =================================================================== */
    QToolBar {{
        background: {theme.surface};
        border: none;
        border-bottom: 1px solid {theme.border};
        spacing: {sm}px;
        padding: {xs}px;
        min-height: {toolbar_h}px;
        max-height: {toolbar_h}px;
    }}

    QToolBar::separator {{
        background: {theme.border};
        width: 1px;
        margin: {xs}px {sm}px;
    }}

    /* Type-scoped: every plain QWidget child of the toolbar (fpsHolder, the
       stretch spacer, any Qt-internal wrapper) shows the toolbar surface
       instead of painting the darker global QWidget bg on real displays
       (§S1.8a-1; offscreen never reproduces the artifact). */
    QToolBar QWidget {{ background: transparent; }}

    /* ===================================================================
       BUTTONS
       =================================================================== */
    QPushButton {{
        background: transparent;
        border: 1px solid {theme.border};
        border-radius: {radius}px;
        padding: 0px {sm}px;
        min-height: {button_h}px;
        max-height: {button_h}px;
        font-size: {fs_sm}px;
        font-weight: {fw_medium};
    }}

    QPushButton:hover {{
        background: {theme.surface_raised};
        border-color: {theme.border_strong};
    }}

    QPushButton:pressed {{
        background: {theme.surface};
        border-color: {theme.accent};
    }}

    /* Toggle-on state reads as "selected", never as a second primary button:
       surface_raised fill + accent border + accent text (S1.7b one-primary). */
    QPushButton:checked {{
        background: {theme.surface_raised};
        border-color: {theme.accent};
        color: {theme.accent};
    }}

    QPushButton:disabled {{
        color: {theme.text_muted};
        border-color: {theme.border_subtle};
        background: transparent;
    }}

    QPushButton:focus {{
        outline: none;
        border-color: {theme.accent};
    }}

    /* Primary action buttons */
    QPushButton#primary {{
        background: {theme.accent};
        color: {theme.text_inverse};
        border-color: {theme.accent};
    }}

    QPushButton#primary:hover {{
        background: {theme.accent_hover};
        border-color: {theme.accent_hover};
    }}

    QPushButton#primary:pressed {{
        background: {theme.accent_active};
        border-color: {theme.accent_active};
    }}

    /* Icon-only buttons */
    QPushButton#icon_button {{
        padding: 0px;
        min-width: {button_h}px;
        max-width: {button_h}px;
    }}

    /* ===================================================================
       TOOL BUTTONS
       =================================================================== */
    QToolButton {{
        background: {theme.surface_raised};
        border: 1px solid {theme.border};
        border-radius: {radius}px;
        padding: {xs}px {sm}px;
        color: {theme.text};
        font-size: {fs_sm}px;
        font-weight: {fw_medium};
    }}

    QToolButton:hover {{
        background: {theme.surface};
        border-color: {theme.accent};
    }}

    /* Checked toggle (Show values / HUD / Play) = toggle-on state, NOT a solid
       accent primary: surface_raised fill + accent border + accent text so the
       single blue primary (Generate) is never rivalled (S1.7b). */
    QToolButton:checked {{
        background: {theme.surface_raised};
        color: {theme.accent};
        border-color: {theme.accent};
    }}

    /* Transport (icon-only) buttons: FLAT at rest — transparent background AND
       border, so no outlined-pill box frames the 16px glyphs (§S1.10a-2). Hover
       is a quiet surface_raised fill; checked (Play->Pause) keeps the accent-
       border toggle look, NEVER a solid fill. The #transportButton id (set in
       base.py) beats the generic QToolButton rest rule; the explicit :checked
       rule below re-wins the accent border over that flat rest rule. Text
       toggles (Show values / HUD) keep the base outlined chrome untouched. */
    QToolButton#transportButton {{
        background: transparent;
        border: 1px solid transparent;
    }}

    QToolButton#transportButton:hover {{
        background: {theme.surface_raised};
    }}

    QToolButton#transportButton:checked {{
        background: {theme.surface_raised};
        color: {theme.accent};
        border-color: {theme.accent};
    }}

    /* Export ▾ menu button: kill the oversized menu-indicator chevron that
       painted over the button edge (the arrow is baked into the text). */
    QToolButton#exportButton::menu-indicator {{
        image: none;
        width: 0px;
    }}

    /* Compare pane Details toggle reads as a flat text button (S1.5). */
    QToolButton#details_toggle {{
        background: transparent;
        border: 1px solid transparent;
    }}

    QToolButton#details_toggle:hover {{
        background: {theme.surface_raised};
        border-color: {theme.border};
    }}

    QToolButton#details_toggle:checked {{
        background: {theme.surface_raised};
        color: {theme.accent};
        border-color: {theme.accent};
    }}

    /* Toolbar overflow chevron: a styled, visibly accented control instead of
       the blank dead-looking pill at narrow widths (S1.7c). */
    QToolBar::extension {{
        background: {theme.surface_raised};
        border: 1px solid {theme.accent};
        border-radius: {radius}px;
        color: {theme.accent};
    }}

    QToolBar::extension:hover {{
        background: {theme.surface};
    }}

    /* FPS cluster holder must not paint the darker global QWidget bg over the
       toolbar surface (real-display artifact; verify LIVE — S1.7c). */
    QWidget#fpsHolder, QWidget#fpsHolder QLabel {{
        background: transparent;
    }}

    /* ===================================================================
       INPUT FIELDS
       =================================================================== */
    QLineEdit {{
        background: {theme.bg};
        border: 1px solid {theme.border};
        border-radius: {radius}px;
        padding: 0px {sm}px;
        min-height: {input_h}px;
        max-height: {input_h}px;
        font-family: {mono};
        font-size: {fs_sm}px;
        selection-background-color: {theme.accent};
    }}

    QLineEdit:focus {{
        border-color: {theme.accent};
        outline: none;
    }}

    QLineEdit:disabled {{
        background: {theme.surface};
        color: {theme.text_muted};
        border-color: {theme.border_subtle};
    }}

    /* ===================================================================
       COMBO BOXES
       =================================================================== */
    QComboBox {{
        background: {theme.bg};
        border: 1px solid {theme.border};
        border-radius: {radius}px;
        padding: 0px {sm}px;
        min-height: {input_h}px;
        max-height: {input_h}px;
        font-size: {fs_sm}px;
    }}

    QComboBox:hover {{
        border-color: {theme.border_strong};
    }}

    QComboBox:focus {{
        border-color: {theme.accent};
    }}

    QComboBox::drop-down {{
        border: none;
        width: {md}px;
    }}

    QComboBox::down-arrow {{
        image: none;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 5px solid {theme.text_secondary};
        width: 0;
        height: 0;
        margin-right: {xs}px;
    }}

    QComboBox QAbstractItemView {{
        background: {theme.surface};
        border: 1px solid {theme.border_strong};
        border-radius: {radius}px;
        padding: {xs}px 0px;
        selection-background-color: {theme.accent};
        outline: none;
    }}

    /* ===================================================================
       SLIDERS
       =================================================================== */
    QSlider {{
        /* Sliders draw via groove/handle sub-controls; an opaque widget bg
           painted a dark box behind the compare FPS slider (user report —
           same cascade disease as the toolbar boxes). */
        background: transparent;
    }}

    QSlider::groove:horizontal {{
        background: {theme.border};
        height: 4px;
        border-radius: 2px;
    }}

    QSlider::handle:horizontal {{
        background: {theme.text};
        border: 2px solid {theme.bg};
        width: 16px;
        height: 16px;
        border-radius: 8px;
        margin: -6px 0;
    }}

    QSlider::handle:horizontal:hover {{
        background: {theme.accent};
    }}

    QSlider::sub-page:horizontal {{
        background: {theme.accent};
        height: 4px;
        border-radius: 2px;
    }}

    /* ===================================================================
       SPIN BOXES
       =================================================================== */
    QSpinBox {{
        background: {theme.bg};
        border: 1px solid {theme.border};
        border-radius: {radius}px;
        padding: 0px {xs}px;
        min-height: {input_h}px;
        max-height: {input_h}px;
        font-family: {mono};
        font-size: {fs_sm}px;
    }}

    QSpinBox:focus {{
        border-color: {theme.accent};
    }}

    QSpinBox::up-button, QSpinBox::down-button {{
        width: 0px;
        height: 0px;
        border: none;
    }}

    /* ===================================================================
       CHECKBOXES
       =================================================================== */
    QCheckBox {{
        spacing: {xs}px;
        font-size: {fs_sm}px;
    }}

    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border: 1px solid {theme.border};
        border-radius: {radius}px;
        background: {theme.bg};
    }}

    QCheckBox::indicator:hover {{
        border-color: {theme.border_strong};
        background: {theme.surface};
    }}

    QCheckBox::indicator:checked {{
        background: {theme.accent};
        border-color: {theme.accent};
    }}

    QCheckBox::indicator:checked:hover {{
        background: {theme.accent_hover};
        border-color: {theme.accent_hover};
    }}

    /* ===================================================================
       LABELS  (hooks: #heading, #caption, #legend, #narrationLabel)
       =================================================================== */
    QLabel {{
        color: {theme.text};
        background: transparent;
        font-size: {fs_sm}px;
    }}

    QLabel#heading {{
        font-size: {fs_lg}px;
        font-weight: {fw_semibold};
        color: {theme.text};
    }}

    QLabel#caption {{
        font-size: {fs_xs}px;
        color: {theme.text_secondary};
    }}

    QLabel#legend {{
        color: {theme.text_secondary};
        background: {theme.surface_raised};
        border: 1px solid {theme.border_subtle};
        border-radius: {radius}px;
        padding: 6px 8px;
        font-size: {fs_xs}px;
    }}

    QLabel#narrationLabel {{
        color: {theme.text_secondary};
        background: transparent;
        font-size: {fs_sm}px;
        padding: 2px 0px;
    }}

    /* ===================================================================
       GROUP BOXES
       =================================================================== */
    QGroupBox {{
        border: 1px solid {theme.border_subtle};
        border-radius: {radius_card}px;
        margin-top: {sm}px;
        padding-top: {sm}px;
        font-size: {fs_sm}px;
        font-weight: {fw_medium};
    }}

    QGroupBox::title {{
        subcontrol-origin: margin;
        left: {sm}px;
        padding: 0px {xs}px;
        background: {theme.bg};
        color: {theme.text_secondary};
    }}

    /* ===================================================================
       STATUS BAR
       =================================================================== */
    QStatusBar {{
        background: {theme.surface};
        border-top: 1px solid {theme.border};
        font-family: {mono};
        font-size: {fs_xs}px;
        color: {theme.text_secondary};
        min-height: {statusbar_h}px;
        max-height: {statusbar_h}px;
    }}

    /* ===================================================================
       SCROLL BARS / AREAS
       =================================================================== */
    QScrollArea {{
        background: transparent;
        border: none;
    }}

    QScrollBar:vertical {{
        background: {theme.bg};
        width: {scrollbar_w}px;
        border: none;
    }}

    QScrollBar::handle:vertical {{
        background: {theme.border_strong};
        border-radius: {radius}px;
        min-height: 20px;
    }}

    QScrollBar::handle:vertical:hover {{
        background: {theme.accent};
    }}

    QScrollBar::add-line:vertical,
    QScrollBar::sub-line:vertical {{
        height: 0px;
    }}

    /* ===================================================================
       TEXT AREAS / LISTS
       =================================================================== */
    QTextEdit, QTextBrowser, QListWidget {{
        background: {theme.bg};
        border: 1px solid {theme.border};
        border-radius: {radius}px;
        padding: {xs}px;
        font-family: {mono};
        font-size: {fs_xs}px;
        selection-background-color: {theme.accent};
    }}

    QTextEdit:focus, QTextBrowser:focus, QListWidget:focus {{
        border-color: {theme.accent};
    }}

    QListWidget::item {{
        padding: {xs}px;
        border-bottom: 1px solid {theme.border_subtle};
    }}

    QListWidget::item:selected {{
        background: {theme.surface_raised};
        color: {theme.text};
    }}

    QListWidget::item:hover {{
        background: {theme.surface};
    }}

    /* Algorithm metadata panel = a surface card, not the sunken input bg
       (Wave-4 single-owner migration of base.apply_theme's per-widget sheet). */
    QTextBrowser#metadataView {{
        background: {theme.surface};
        color: {theme.text};
    }}

    /* ===================================================================
       SPLITTERS
       =================================================================== */
    QSplitter::handle {{
        background: {theme.border};
    }}

    QSplitter::handle:horizontal {{
        width: 1px;
    }}

    QSplitter::handle:vertical {{
        height: 1px;
    }}

    QSplitter::handle:hover {{
        background: {theme.accent};
    }}

    /* ===================================================================
       TAB WIDGET (retained until Wave 3 removes tabs)
       =================================================================== */
    QTabWidget {{
        background: {theme.bg};
    }}

    QTabWidget::pane {{
        border: 1px solid {theme.border};
        background: {theme.bg};
        border-radius: 0px;
    }}

    QTabWidget::tab-bar {{
        alignment: left;
    }}

    QTabBar {{
        background: {theme.surface};
    }}

    QTabBar::tab {{
        background: {theme.surface};
        color: {theme.text_secondary};
        padding: 8px 16px;
        margin-right: 2px;
        border: 1px solid {theme.border};
        border-bottom: none;
        border-top-left-radius: {radius}px;
        border-top-right-radius: {radius}px;
        font-size: {fs_sm}px;
        font-weight: {fw_medium};
    }}

    QTabBar::tab:selected {{
        background: {theme.bg};
        color: {theme.text};
        border-color: {theme.border_strong};
        border-bottom: 1px solid {theme.bg};
        margin-bottom: -1px;
    }}

    QTabBar::tab:hover:!selected {{
        background: {theme.surface_raised};
        color: {theme.text};
    }}

    /* ===================================================================
       DIALOGS - compare uses non-native dialogs that inherit this sheet
       =================================================================== */
    QDialog, QMessageBox, QFileDialog {{
        background: {theme.bg};
        color: {theme.text};
    }}

    QDialog QLabel, QMessageBox QLabel, QFileDialog QLabel {{
        background: transparent;
        color: {theme.text};
    }}

    /* ===================================================================
       LAUNCHER MODE CARDS (contract 4)
       =================================================================== */
    QFrame#modeCard {{
        background: {theme.surface};
        border: 1px solid {theme.border};
        border-radius: {radius_card}px;
    }}

    QFrame#modeCard[hover="true"] {{
        border: 1px solid {theme.accent};
        background: {theme.surface_raised};
    }}

    /* ===================================================================
       COMPARE MODE - object-name selectors migrated from compare_theme.py
       (deterministic rule B3: live-in-window.py selectors, tokenized)
       =================================================================== */
    QWidget#compare_root {{
        background: {theme.bg};
    }}

    QWidget#controls_container {{
        background: transparent;
        border: none;
    }}

    QFrame#compare_card, QFrame#dataset_card, QFrame#transport_card {{
        background-color: {theme.surface};
        border: none;
        padding: 4px;
        margin: 0px;
    }}

    QFrame#dataset_card {{
        border-top-left-radius: {radius}px;
        border-top-right-radius: {radius}px;
        border-top: 1px solid {theme.border_subtle};
        border-left: 1px solid {theme.border_subtle};
        border-right: 1px solid {theme.border_subtle};
    }}

    QFrame#transport_card {{
        border-bottom-left-radius: {radius}px;
        border-bottom-right-radius: {radius}px;
        border-bottom: 1px solid {theme.border_subtle};
        border-left: 1px solid {theme.border_subtle};
        border-right: 1px solid {theme.border_subtle};
    }}

    QWidget#compare_pane_container {{
        background: {theme.surface};
        border: 1px solid {theme.border};
        border-radius: {radius}px;
        padding: {sm}px;
    }}

    QLabel#control_label {{
        color: {theme.text_secondary};
        font-size: {fs_sm}px;
        font-weight: {fw_medium};
        margin-right: {xs}px;
    }}

    QLabel#compare_hint {{
        color: {theme.text_secondary};
        font-size: {fs_xs}px;
        padding: 2px 0px;
        background: transparent;
    }}

    QLabel#compare_pane_title {{
        font-weight: {fw_semibold};
        font-size: {fs_xl}px;
        color: {theme.text};
    }}

    QPushButton#generate_button {{
        background: {theme.accent};
        color: {theme.text_inverse};
        border: none;
        border-radius: {radius}px;
        font-weight: {fw_medium};
        padding: 2px {sm}px;
        min-height: {button_h - 4}px;
        max-height: {button_h - 4}px;
    }}

    QPushButton#generate_button:hover {{
        background: {theme.accent_hover};
    }}

    QPushButton#generate_button:pressed {{
        background: {theme.accent_active};
    }}

    QPushButton#transport_button {{
        background: transparent;
        border: 1px solid {theme.border};
        border-radius: {radius}px;
        padding: 2px {xs}px;
        min-height: {button_h - 4}px;
        max-height: {button_h - 4}px;
        min-width: 60px;
    }}

    QPushButton#transport_button:hover {{
        background: {theme.surface_raised};
        border-color: {theme.accent};
    }}

    QPushButton#transport_button:pressed {{
        background: {theme.surface};
        border-color: {theme.accent};
    }}

    /* ===================================================================
       SINGLE-WINDOW SIDEBAR (Wave-3 chrome migrated from window.py — the
       QStyledItemDelegate owns every row's fill/hover/selection/indicator,
       so the widget rule stays chrome-only and native item selection is
       suppressed here, S1.7a).
       =================================================================== */
    QTreeWidget#algoSidebar {{
        background: {theme.surface};
        color: {theme.text};
        border: none;
        border-right: 1px solid {theme.border};
        outline: 0;
        selection-background-color: transparent;
        selection-color: {theme.text};
    }}

    /* ===================================================================
       STAT CHIPS (Wave-3 chrome migrated from base._apply_custom_styles)
       =================================================================== */
    QFrame#statChips {{
        background: transparent;
        border: none;
    }}

    QFrame#statChips QLabel {{
        background: {theme.surface_raised};
        border: 1px solid {theme.border_subtle};
        border-radius: 12px;
        padding: 4px 10px;
    }}

    /* ===================================================================
       CANVAS CARD — single mode = surface card; compare mode = inert
       (compareMode dynamic property; a third border read as a triple
       rectangle around the focused pane, Wave-3 user report).
       =================================================================== */
    QFrame#canvasCard {{
        background: {theme.surface};
        border: 1px solid {theme.border_subtle};
        border-radius: {radius_card}px;
    }}

    QFrame#canvasCard[compareMode="true"] {{
        background: transparent;
        border: none;
    }}

    QWidget#legendRow {{
        background: transparent;
    }}

    QLabel#legendChip {{
        background: transparent;
    }}

    /* ===================================================================
       NARRATION CALLOUT CARD (Wave-3 chrome migrated; #narrationLabel rule
       already lives in the LABELS section above)
       =================================================================== */
    QFrame#narrationCard {{
        background: {theme.surface_raised};
        border-left: 3px solid {theme.accent};
        border-radius: {radius}px;
    }}

    QLabel#narrationIcon {{
        color: {theme.accent};
        font-weight: {fw_semibold};
        background: transparent;
    }}
    """


def apply_app_theme(app: QApplication, theme: Theme) -> None:
    """Apply the unified stylesheet to the whole application.

    This is the ONLY ``QApplication.setStyleSheet`` call site in the codebase.
    Every window, dialog and message box inherits from it.
    """
    app.setStyleSheet(generate_stylesheet(theme))
