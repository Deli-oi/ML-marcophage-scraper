"""
extract/xml_parser.py — Parse JATS XML from PMC article packages.

Extracts figure metadata (label, caption, graphic ref) and maps graphic
references to actual image files present in the extracted package directory.

JATS XML reference: https://jats.nlm.nih.gov/archiving/tag-library/
"""

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET

logger = logging.getLogger(__name__)

# JATS namespace map (different PMC articles use slightly different URIs)
_NS_VARIANTS = [
    {"jats": "http://jats.nlm.nih.gov/ns/archiving/2.0/"},
    {"jats": "https://jats.nlm.nih.gov/ns/archiving/2.0/"},
    {"jats": "http://dtd.nlm.nih.gov/publishing/2.3"},
    {},  # no namespace fallback
]

XLINK = "http://www.w3.org/1999/xlink"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".gif", ".png", ".tif", ".tiff"}


@dataclass
class FigureRecord:
    label: str
    caption: str
    graphic_ref: str          # value of xlink:href on <graphic>
    file_path: Optional[Path] # resolved path to image file (may be None)
    is_supplementary: bool = False


def _strip_ns(tag: str) -> str:
    """Remove namespace URI from an ElementTree tag string."""
    return re.sub(r"\{[^}]*\}", "", tag)


def _get_text(el: Optional[ET.Element]) -> str:
    if el is None:
        return ""
    return " ".join((el.itertext()))


def _find_figures(root: ET.Element) -> list[ET.Element]:
    """Return all <fig> elements regardless of namespace."""
    results = []
    for el in root.iter():
        if _strip_ns(el.tag) == "fig":
            results.append(el)
    return results


def _get_graphic_ref(fig_el: ET.Element) -> str:
    """Return the xlink:href value from the first <graphic> child."""
    for child in fig_el.iter():
        if _strip_ns(child.tag) == "graphic":
            href = child.get(f"{{{XLINK}}}href") or child.get("href") or ""
            return href
    return ""


def _is_supplementary(fig_el: ET.Element) -> bool:
    specific_use = fig_el.get("specific-use", "")
    return "supplementary" in specific_use.lower()


def _resolve_image(graphic_ref: str, article_dir: Path) -> Optional[Path]:
    """
    Find the actual image file for a graphic reference.

    PMC packages store images with filenames like 'nihms12345f1.jpg'; the
    graphic_ref in XML is typically the stem without extension.
    """
    if not graphic_ref:
        return None

    stem = Path(graphic_ref).stem.lower()

    for candidate in article_dir.rglob("*"):
        if candidate.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        if candidate.stem.lower() == stem:
            return candidate
        # Partial match fallback: graphic_ref is a suffix of the filename
        if candidate.stem.lower().endswith(stem) or stem in candidate.stem.lower():
            return candidate

    return None


def parse_article_xml(xml_path: Path) -> list[FigureRecord]:
    """
    Parse a JATS XML file and return FigureRecord objects for each figure.

    Args:
        xml_path: Path to the .nxml or .xml file inside an extracted PMC package.

    Returns:
        List of FigureRecord (one per <fig> element in the XML).
    """
    try:
        tree = ET.parse(str(xml_path))
    except ET.ParseError as exc:
        logger.warning("XML parse error in %s: %s", xml_path, exc)
        return []

    root = tree.getroot()
    article_dir = xml_path.parent
    records: list[FigureRecord] = []

    for fig_el in _find_figures(root):
        # Label
        label_el = None
        for child in fig_el:
            if _strip_ns(child.tag) == "label":
                label_el = child
                break
        label = _get_text(label_el).strip() or "Unknown"

        # Caption (concatenate all text under <caption>)
        caption_el = None
        for child in fig_el:
            if _strip_ns(child.tag) == "caption":
                caption_el = child
                break
        caption = _get_text(caption_el).strip()

        graphic_ref = _get_graphic_ref(fig_el)
        file_path = _resolve_image(graphic_ref, article_dir)
        is_supp = _is_supplementary(fig_el)

        records.append(FigureRecord(
            label=label,
            caption=caption,
            graphic_ref=graphic_ref,
            file_path=file_path,
            is_supplementary=is_supp,
        ))

    logger.debug("xml_parser: %d figures found in %s", len(records), xml_path.name)
    return records
