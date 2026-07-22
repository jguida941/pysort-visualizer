"""Central design system for PySort Visualizer.

This module defines all design tokens including colors, spacing, typography,
and component specifications for a consistent, professional UI.
"""

from __future__ import annotations

from dataclasses import dataclass

# ============================================================================
# GRID SYSTEM - All spacing must be multiples of 8px
# ============================================================================

GRID_UNIT = 8

SPACING = {
    "none": 0,
    "xs": GRID_UNIT,  # 8px
    "sm": GRID_UNIT * 2,  # 16px
    "md": GRID_UNIT * 3,  # 24px
    "lg": GRID_UNIT * 4,  # 32px
    "xl": GRID_UNIT * 6,  # 48px
    "xxl": GRID_UNIT * 8,  # 64px
}

# ============================================================================
# DIMENSIONS - Component sizes aligned to grid
# ============================================================================

DIMENSIONS = {
    "toolbar_height": GRID_UNIT * 6,  # 48px
    "statusbar_height": GRID_UNIT * 3,  # 24px
    "button_height": GRID_UNIT * 4,  # 32px
    "button_icon_size": GRID_UNIT * 2,  # 16px
    "input_height": GRID_UNIT * 4,  # 32px
    "slider_height": GRID_UNIT * 4,  # 32px
    "min_panel_width": GRID_UNIT * 30,  # 240px
    "scrollbar_width": GRID_UNIT,  # 8px
    "border_radius": 4,  # 4px (not grid-aligned)
    "border_width": 1,  # 1px (not grid-aligned)
}

# ============================================================================
# THEME TOKENS - Single source of truth for the whole application (Wave 2)
# ============================================================================
#
# Flat, prefix-namespaced token bundle. Future domains extend with prefixed
# fields (chart_*, code_*, ...) when their phase arrives; op_/viz_ are the
# precedent. Radius 6/10 is an intentional new visual language (supersedes the
# legacy 4px). Stored QSettings values remain "dark"/"high-contrast"; the
# theme_for_settings() boundary maps them to the Theme instances below.


@dataclass(frozen=True)
class Theme:
    name: str
    is_dark: bool
    bg: str
    surface: str
    surface_raised: str
    border: str
    border_subtle: str
    border_strong: str
    text: str
    text_secondary: str
    text_muted: str
    text_inverse: str
    accent: str
    accent_hover: str
    accent_active: str
    success: str
    warning: str
    danger: str
    viz_bg: str
    bar: str
    bar_outline: str
    op_compare: str
    op_swap: str
    op_pivot: str
    op_merge: str
    op_key: str
    op_shift: str
    op_confirm: str
    hud_text: str
    list_hover: str
    list_selected: str
    radius_control: int = 6
    radius_card: int = 10


MIDNIGHT = Theme(
    name="midnight",
    is_dark=True,
    bg="#0d1117",
    surface="#161b22",
    surface_raised="#1c2330",
    border="#2d3648",
    border_subtle="#232b3a",
    border_strong="#3d4a63",
    text="#e6edf3",
    text_secondary="#9aa7b8",
    text_muted="#6b7689",
    text_inverse="#0d1117",
    accent="#4a9eff",
    accent_hover="#6bb1ff",
    accent_active="#2d7dd8",
    success="#3fb950",
    warning="#d29922",
    danger="#f85149",
    viz_bg="#0d1117",
    bar="#4a9eff",
    bar_outline="#0d0f14",
    op_compare="#fbbf24",
    op_swap="#f87171",
    op_pivot="#4ade80",
    op_merge="#a78bfa",
    op_key="#06b6d4",
    op_shift="#fb923c",
    op_confirm="#34d399",
    hud_text="#e6edf3",
    list_hover="#182230",
    list_selected="#1c2939",
)

PAPER = Theme(
    name="paper",
    is_dark=False,
    bg="#f6f8fa",
    surface="#ffffff",
    surface_raised="#eef1f5",
    border="#d0d7de",
    border_subtle="#e3e8ee",
    border_strong="#afb8c1",
    text="#1f2328",
    text_secondary="#57606a",
    text_muted="#8b949e",
    text_inverse="#ffffff",
    accent="#0969da",
    accent_hover="#218bff",
    accent_active="#0550ae",
    success="#1a7f37",
    warning="#9a6700",
    danger="#cf222e",
    viz_bg="#ffffff",
    bar="#0969da",
    bar_outline="#d0d7de",
    op_compare="#bf8700",
    op_swap="#cf222e",
    op_pivot="#1a7f37",
    op_merge="#8250df",
    op_key="#0598bc",
    op_shift="#bc4c00",
    op_confirm="#1a7f37",
    hud_text="#1f2328",
    list_hover="#eef1f5",
    list_selected="#ddeafb",
)

THEMES: dict[str, Theme] = {
    "midnight": MIDNIGHT,
    "paper": PAPER,
}


def get_theme(name: str) -> Theme:
    """Return the Theme registered under ``name`` (fallback: MIDNIGHT)."""
    return THEMES.get(name, MIDNIGHT)


def theme_for_settings(value: str) -> Theme:
    """Map a stored QSettings ``ui/theme`` literal to a Theme.

    The single boundary between the legacy stored literals ("dark" /
    "high-contrast") and the new Theme tokens. Unknown -> MIDNIGHT.
    """
    if value == "high-contrast":
        return PAPER
    return MIDNIGHT


# ============================================================================
# COLOR PALETTE - Legacy dict, re-pointed at MIDNIGHT tokens (back-compat)
# ============================================================================
# Kept working for remaining consumers (flip_card.py, tests). Values mirror
# the MIDNIGHT Theme so there is a single source of truth. New code should use
# get_theme()/theme_for_settings() and the Theme fields directly.

COLORS = {
    # Background layers
    "bg_primary": MIDNIGHT.bg,
    "bg_secondary": MIDNIGHT.surface,
    "bg_tertiary": MIDNIGHT.surface_raised,
    # Borders
    "border_default": MIDNIGHT.border,
    "border_subtle": MIDNIGHT.border_subtle,
    "border_strong": MIDNIGHT.border_strong,
    "border_focus": MIDNIGHT.accent,
    # Text
    "text_primary": MIDNIGHT.text,
    "text_secondary": MIDNIGHT.text_secondary,
    "text_tertiary": MIDNIGHT.text_muted,
    "text_inverse": MIDNIGHT.text_inverse,
    # Interactive states
    "accent": MIDNIGHT.accent,
    "accent_hover": MIDNIGHT.accent_hover,
    "accent_active": MIDNIGHT.accent_active,
    # Semantic colors
    "success": MIDNIGHT.success,
    "warning": MIDNIGHT.warning,
    "error": MIDNIGHT.danger,
    "info": MIDNIGHT.accent,
    # Visualization specific
    "bar_default": MIDNIGHT.bar,
    "bar_compare": MIDNIGHT.op_compare,
    "bar_swap": MIDNIGHT.op_swap,
    "bar_pivot": MIDNIGHT.op_pivot,
    "bar_complete": MIDNIGHT.op_confirm,
}

# ============================================================================
# TYPOGRAPHY - System fonts for best rendering
# ============================================================================

FONTS = {
    "family": {
        "sans": '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
        "mono": '"SF Mono", Monaco, Consolas, "Courier New", monospace',
    },
    "size": {
        "xs": 11,
        "sm": 12,
        "md": 13,
        "lg": 14,
        "xl": 16,
        "xxl": 20,
    },
    "weight": {
        "normal": 400,
        "medium": 500,
        "semibold": 600,
        "bold": 700,
    },
    "line_height": {
        "tight": 1.2,
        "normal": 1.5,
        "relaxed": 1.75,
    },
}

# ============================================================================
# SHADOWS / ANIMATIONS / Z_INDEX / BREAKPOINTS - reserved (not yet consumed by
# the Wave-2 stylesheet; retained for future phases, do not delete).
# ============================================================================

SHADOWS = {
    "none": "none",
    "sm": "0 1px 2px rgba(0, 0, 0, 0.4)",
    "md": "0 2px 4px rgba(0, 0, 0, 0.5)",
    "lg": "0 4px 8px rgba(0, 0, 0, 0.6)",
    "xl": "0 8px 16px rgba(0, 0, 0, 0.7)",
    "focus": f'0 0 0 3px {COLORS["accent"]}33',  # 20% opacity
}

# ============================================================================
# ANIMATIONS - Smooth, professional transitions
# ============================================================================

ANIMATIONS = {
    "duration": {
        "instant": 0,
        "fast": 150,
        "normal": 250,
        "slow": 350,
    },
    "easing": {
        "linear": "linear",
        "ease_in": "ease-in",
        "ease_out": "ease-out",
        "ease_in_out": "ease-in-out",
        "spring": "cubic-bezier(0.68, -0.55, 0.265, 1.55)",
    },
}

# ============================================================================
# Z-INDEX LAYERS - Consistent stacking order
# ============================================================================

Z_INDEX = {
    "base": 0,
    "raised": 10,
    "dropdown": 100,
    "sticky": 200,
    "overlay": 300,
    "modal": 400,
    "popover": 500,
    "tooltip": 600,
    "notification": 700,
}

# ============================================================================
# BREAKPOINTS - Responsive design thresholds
# ============================================================================

BREAKPOINTS = {
    "mobile": 640,
    "tablet": 768,
    "desktop": 1024,
    "wide": 1280,
    "ultrawide": 1536,
}

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================


def snap_to_grid(value: int) -> int:
    """Snap a value to the nearest grid unit."""
    return round(value / GRID_UNIT) * GRID_UNIT


def get_spacing(size: str) -> int:
    """Get spacing value by size name."""
    return SPACING.get(size, SPACING["md"])


def get_color(name: str, opacity: float = 1.0) -> str:
    """Get color with optional opacity."""
    color = COLORS.get(name, COLORS["text_primary"])
    if opacity >= 1.0:
        return color
    # Convert hex to rgba
    import re

    match = re.match(r"^#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})$", color)
    if match:
        r, g, b = (int(x, 16) for x in match.groups())
        return f"rgba({r}, {g}, {b}, {opacity})"
    return color


def get_font_style(size: str = "md", weight: str = "normal", family: str = "sans") -> dict:
    """Get complete font style specification."""
    return {
        "family": FONTS["family"][family],
        "size": FONTS["size"][size],
        "weight": FONTS["weight"][weight],
    }
