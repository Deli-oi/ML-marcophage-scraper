"""
extract/metadata_extractor.py — Rule-based caption parser.

Extracts structured macrophage metadata from figure captions using
regex and keyword matching. No LLM or API calls.
"""

import re
from typing import Optional


# ── Compiled patterns ─────────────────────────────────────────────────────────

_MICROSCOPY = [
    (re.compile(r"\bTIRF\b", re.I),                       "TIRF"),
    (re.compile(r"\bSTED\b|\bSTORM\b|\bPALM\b", re.I),   "super-resolution"),
    (re.compile(r"\bconfocal\b", re.I),                    "confocal"),
    (re.compile(r"\bfluoresc", re.I),                      "fluorescence"),
    (re.compile(r"\bphase.?contrast\b", re.I),             "phase-contrast"),
    (re.compile(r"\bbright.?field\b", re.I),               "bright-field"),
    (re.compile(r"\blive.?imag", re.I),                    "live-imaging"),
    (re.compile(r"\belectron\s+microscop", re.I),          "electron"),
    (re.compile(r"\bSEM\b|\bTEM\b|\bcryo.?EM\b", re.I),   "electron"),
    (re.compile(r"\bDIC\b|\bNomarski\b", re.I),            "DIC"),
]

_SPECIES = [
    (re.compile(r"\bmouse\b|\bmurine\b|\bMus\b", re.I),   "mouse"),
    (re.compile(r"\bhuman\b|\bHomo\b", re.I),              "human"),
    (re.compile(r"\brat\b|\bRattus\b", re.I),              "rat"),
    (re.compile(r"\biPSC\b|\bIPSC\b|\binduced\s+pluripotent", re.I), "IPSC"),
    (re.compile(r"\bporcine\b|\bpig\b", re.I),             "porcine"),
    (re.compile(r"\bzebrafish\b", re.I),                   "zebrafish"),
]

_TISSUE = [
    (re.compile(r"\bbone.?marrow\b|\bBMDM\b", re.I),      "bone-marrow"),
    (re.compile(r"\balveolar\b", re.I),                    "alveolar"),
    (re.compile(r"\bliver\b|\bkupffer\b", re.I),           "liver"),
    (re.compile(r"\bperitoneal\b", re.I),                  "peritoneal"),
    (re.compile(r"\bbuffy\s*coat\b", re.I),                "buffy-coat"),
    (re.compile(r"\bbrain\b|\bmicroglia\b", re.I),         "brain"),
    (re.compile(r"\bskin\b|\bderm", re.I),                 "skin"),
    (re.compile(r"\blung\b", re.I),                        "lung"),
    (re.compile(r"\bgut\b|\bintestin", re.I),              "gut"),
    (re.compile(r"\bladipose\b|\bfat\s+tissue\b", re.I),   "adipose"),
]

_PHENOTYPE = [
    (re.compile(r"\bM2[aA]\b"),  "M2a"),
    (re.compile(r"\bM2[bB]\b"),  "M2b"),
    (re.compile(r"\bM2[cC]\b"),  "M2c"),
    (re.compile(r"\bM2[dD]\b"),  "M2d"),
    (re.compile(r"\bM1\b"),      "M1"),
    (re.compile(r"\bM2\b"),      "M2"),
    (re.compile(r"\bM0\b"),      "M0"),
    (re.compile(r"\bpro.?inflammatory\s+macrophage", re.I),  "M1"),
    (re.compile(r"\banti.?inflammatory\s+macrophage", re.I), "M2"),
    (re.compile(r"\balternatively\s+activated", re.I),       "M2"),
    (re.compile(r"\bclassically\s+activated", re.I),         "M1"),
]

# Common macrophage treatments / stimuli
_TREATMENT_TERMS = [
    "IL-4", "IL-13", "IL-10", "IL-33", "IL-6", "IL-1β", "IL-1b",
    "LPS", "IFN-γ", "IFN-g", "TNF-α", "TNF-a",
    "M-CSF", "GM-CSF", "M‑CSF", "GM‑CSF",
    "IL-2", "IL-17", "PMA", "ATP", "nigericin",
    "dexamethasone", "rosiglitazone", "TSLP",
]
_TREATMENT_PATTERN = re.compile(
    "|".join(re.escape(t) for t in _TREATMENT_TERMS), re.I
)
_CONTROL_PATTERN = re.compile(
    r"\b(control|ctrl|untreated|vehicle|PBS|DMSO|mock)\b", re.I
)

_DOSE_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:ng|μg|ug|µg|mg|nM|μM|uM|µM|mM|IU|U)\s*/\s*(?:mL|L|ml|μL|uL|µL))",
    re.I,
)

_TIME_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:h(?:ours?)?|min(?:utes?)?|days?|weeks?))"
    r"(?:\s*(?:post|after|of\s+(?:treatment|stimulation|incubation)))?",
    re.I,
)

# Staining targets: CD markers, common dyes, proteins
_STAIN_TERMS = [
    "DAPI", "Hoechst", "propidium iodide", "PI",
    "phalloidin", "F-actin", "actin",
    "CD14", "CD16", "CD68", "CD163", "CD206", "CD11b", "CD11c",
    "CD80", "CD86", "MHC-II", "MHC II", "HLA-DR",
    "iNOS", "Arg1", "arginase", "COX-2",
    "MARCO", "SR-A", "Dectin", "TLR4",
    "Iba1", "IBA1", "P2RY12",
    "GFP", "YFP", "RFP", "mCherry", "tdTomato",
    "FITC", "PE", "APC", "Cy5", "Cy3", "Alexa",
    "tubulin", "vimentin", "fibronectin",
    "LAMP1", "LC3", "p62",
]
_STAIN_PATTERN = re.compile(
    "|".join(re.escape(t) for t in _STAIN_TERMS), re.I
)

_WT_PATTERN = re.compile(r"\bwild.?type\b|\bWT\b", re.I)
_TRANSGENE_PATTERN = re.compile(
    r"\b(\w+(?:Cre|GFP|YFP|RFP|tdTomato|mCherry|luciferase|Flox|fl/fl|lox))\b",
    re.I,
)
_AGE_PATTERN = re.compile(
    r"(\d+(?:[–\-]\d+)?\s*(?:week|month|day|year)s?\s*(?:-?\s*old)?)",
    re.I,
)

_IS_MACRO_PATTERN = re.compile(
    r"\b(macrophage|BMDM|bone.?marrow.?derived|alveolar\s+macrophage"
    r"|microglia|kupffer|monocyte.?derived)\b",
    re.I,
)


# ── Public API ────────────────────────────────────────────────────────────────

def extract_metadata(caption: str, title: str = "", label: str = "") -> Optional[dict]:
    """
    Parse a figure caption and return a structured metadata dict.

    Returns None if caption is empty.
    """
    if not caption and not title:
        return None

    text = f"{label} {title} {caption}"

    # is_macrophage_image
    is_macro = bool(_IS_MACRO_PATTERN.search(text))

    # microscopy_type — first match wins (ordered most→least specific)
    microscopy_type = None
    for pattern, label_val in _MICROSCOPY:
        if pattern.search(text):
            microscopy_type = label_val
            break

    # donor_species
    donor_species = None
    for pattern, val in _SPECIES:
        if pattern.search(text):
            donor_species = val
            break

    # tissue_source
    tissue_source = None
    for pattern, val in _TISSUE:
        if pattern.search(text):
            tissue_source = val
            break

    # macrophage_phenotype
    macrophage_phenotype = None
    for pattern, val in _PHENOTYPE:
        if pattern.search(text):
            macrophage_phenotype = val
            break

    # treatment
    found_treatments = list(dict.fromkeys(  # deduplicated, order-preserving
        m.group(0) for m in _TREATMENT_PATTERN.finditer(text)
    ))
    if not found_treatments and _CONTROL_PATTERN.search(text):
        found_treatments = ["control"]

    # treatment_dose
    dose_match = _DOSE_PATTERN.search(caption)
    treatment_dose = dose_match.group(1) if dose_match else None

    # incubation_time
    time_match = _TIME_PATTERN.search(caption)
    incubation_time = time_match.group(1) if time_match else None

    # stain_targets
    stains = list(dict.fromkeys(
        m.group(0) for m in _STAIN_PATTERN.finditer(text)
    ))

    # wildtype / transgene
    is_wildtype = bool(_WT_PATTERN.search(text))
    tg_match = _TRANSGENE_PATTERN.search(text)
    transgene = tg_match.group(1) if tg_match and not is_wildtype else None

    # donor_age
    age_match = _AGE_PATTERN.search(text)
    donor_age = age_match.group(1) if age_match else None

    return {
        "is_macrophage_image": is_macro,
        "microscopy_type": microscopy_type,
        "donor_species": donor_species,
        "tissue_source": tissue_source,
        "is_wildtype": is_wildtype if (is_wildtype or transgene) else None,
        "transgene": transgene,
        "macrophage_phenotype": macrophage_phenotype or ("unknown" if is_macro else None),
        "treatment": found_treatments or None,
        "treatment_dose": treatment_dose,
        "incubation_time": incubation_time,
        "stain_targets": stains or None,
        "donor_age": donor_age,
        "confidence": None,          # no confidence score for rule-based
        "extraction_model": "rule-based",
    }


def extract_batch(figures: list[dict]) -> list[Optional[dict]]:
    """Run extract_metadata() over a list of figure dicts."""
    return [
        extract_metadata(
            caption=f.get("caption", ""),
            title=f.get("title", ""),
            label=f.get("figure_label", ""),
        )
        for f in figures
    ]
