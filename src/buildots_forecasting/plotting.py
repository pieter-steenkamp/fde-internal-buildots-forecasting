"""Shared chart styling for notebooks: one palette, thin marks, recessive axes."""

from __future__ import annotations

import matplotlib as mpl
from matplotlib.colors import LinearSegmentedColormap

# Categorical slots, assigned in fixed order (never cycled).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"

# Single-hue sequential ramp (light -> dark blue) for magnitude heatmaps.
SEQUENTIAL = LinearSegmentedColormap.from_list(
    "blue_seq", ["#f4f9ff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
)

# Diverging ramp (blue <- neutral grey -> red) for signed values such as correlations.
DIVERGING = LinearSegmentedColormap.from_list(
    "blue_red_div", ["#0e3d7e", "#2370cd", "#9dc8f7", "#efefef", "#f7a8a8", "#ec4647", "#a8292a"]
)

# Neutral ink for a reference series drawn next to a coloured one (e.g. a forecast).
REFERENCE = "#8a8a8a"

# Fixed tier -> colour mapping so a tier keeps its colour in every chart.
TIER_ORDER = [
    "Manual Positioning Tasks Tier 1",
    "Refinement Tier 1",
    "Annotation Basic Annotator",
    "Annotation Basic Reviewer",
    "Annotation Advanced Reviewer",
    "Annotation Tier 2",
]
TIER_COLORS = {t: SERIES[i] for i, t in enumerate(TIER_ORDER)}


def tier_color(tier: str) -> str:
    return TIER_COLORS.get(tier, "#9c9c9c")


def apply_style() -> None:
    mpl.rcParams.update(
        {
            "figure.figsize": (11, 4),
            "figure.dpi": 110,
            "axes.edgecolor": GRID,
            "axes.labelcolor": TEXT_SECONDARY,
            "axes.titlecolor": TEXT_PRIMARY,
            "axes.titlesize": 12,
            "axes.titleweight": "semibold",
            "axes.titlelocation": "left",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "xtick.color": TEXT_SECONDARY,
            "ytick.color": TEXT_SECONDARY,
            "lines.linewidth": 2,
            "legend.frameon": False,
            "legend.labelcolor": TEXT_SECONDARY,
            "font.size": 9.5,
        }
    )
