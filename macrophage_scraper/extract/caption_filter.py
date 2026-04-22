"""
extract/caption_filter.py — Keyword pre-filter for figure captions.

Runs before the expensive Claude API call to drop figures that are clearly
not macrophage microscopy images (e.g. flow cytometry gating plots, graphs,
western blots described with no macrophage terms).

Returns True if the caption passes and should be sent to the LLM.
"""

import re
from config import MACROPHAGE_KEYWORDS, MICROSCOPY_KEYWORDS

# Compile once at import time
_MACRO_PATTERN = re.compile(
    "|".join(re.escape(k) for k in MACROPHAGE_KEYWORDS),
    re.IGNORECASE,
)
_MICRO_PATTERN = re.compile(
    "|".join(re.escape(k) for k in MICROSCOPY_KEYWORDS),
    re.IGNORECASE,
)

# Terms that strongly suggest the figure is NOT a microscopy image
_EXCLUSION_PATTERN = re.compile(
    r"\b(western blot|immunoblot|ELISA|qPCR|qRT-PCR|flow cytometry|FACS"
    r"|bar graph|scatter plot|line graph|pie chart|venn diagram"
    r"|protein expression|gene expression|RNA-seq|RNAseq|scRNA|single.cell RNA"
    r"|schematic|diagram|cartoon|illustration|model)\b",
    re.IGNORECASE,
)


def passes_filter(caption: str, label: str = "") -> bool:
    """
    Return True if the caption looks like a macrophage microscopy figure.

    Requires:
      - At least one macrophage keyword in caption OR label.
      - No strong exclusion keywords (unless microscopy keywords also present).
    """
    combined = f"{label} {caption}"

    has_macro = bool(_MACRO_PATTERN.search(combined))
    has_micro = bool(_MICRO_PATTERN.search(combined))
    has_exclusion = bool(_EXCLUSION_PATTERN.search(combined))

    if not has_macro:
        return False

    # If caption has an exclusion term but also a microscopy term, keep it
    # (e.g. "Flow cytometry and confocal microscopy of macrophages" — keep)
    if has_exclusion and not has_micro:
        return False

    return True


def filter_figures(figures: list[dict]) -> list[dict]:
    """
    Filter a list of figure dicts (must have 'caption' and 'figure_label' keys).

    Returns only those passing the keyword filter.
    """
    return [f for f in figures if passes_filter(f.get("caption", ""), f.get("figure_label", ""))]
