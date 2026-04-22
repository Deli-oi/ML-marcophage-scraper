"""
fetch/pdf_fetcher.py — Extract images from PDF files using PyMuPDF.

Used as a fallback when an article has no JATS XML or the XML lacks
embedded figure data. Extracts every image from the PDF and returns
(image_bytes, extension, page_number, image_index) tuples.

Requires: pip install pymupdf
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)

MIN_DIMENSION = 100   # pixels — skip tiny icons/bullets
MIN_BYTES = 5_000     # bytes — skip very small images


@dataclass
class ExtractedImage:
    data: bytes
    ext: str       # "png", "jpeg", "tiff", "gif", etc.
    page: int
    index: int     # image index within the page
    width: int
    height: int


def extract_images_from_pdf(pdf_path: Path) -> Iterator[ExtractedImage]:
    """
    Yield every qualifying image embedded in *pdf_path*.

    Uses extract_image() to preserve original encoding (no re-compression).
    Falls back to Pixmap rendering for CMYK images.
    """
    doc = fitz.open(str(pdf_path))
    seen_xrefs: set[int] = set()

    for page_num, page in enumerate(doc):
        for img_index, img_info in enumerate(page.get_images(full=True)):
            xref = img_info[0]
            if xref in seen_xrefs:
                continue
            seen_xrefs.add(xref)

            try:
                img_dict = doc.extract_image(xref)
            except Exception as exc:
                logger.debug("Could not extract xref %d: %s", xref, exc)
                continue

            data = img_dict.get("image", b"")
            ext = img_dict.get("ext", "png")
            w = img_dict.get("width", 0)
            h = img_dict.get("height", 0)

            if w < MIN_DIMENSION or h < MIN_DIMENSION or len(data) < MIN_BYTES:
                continue

            # Handle CMYK: re-render as RGB PNG via Pixmap
            cs = img_dict.get("colorspace")
            if cs and cs > 3:  # CMYK has 4 channels
                try:
                    pix = fitz.Pixmap(doc, xref)
                    pix_rgb = fitz.Pixmap(fitz.csRGB, pix)
                    data = pix_rgb.tobytes("png")
                    ext = "png"
                    w, h = pix_rgb.width, pix_rgb.height
                    pix_rgb = None
                    pix = None
                except Exception as exc:
                    logger.debug("CMYK conversion failed for xref %d: %s", xref, exc)
                    continue

            yield ExtractedImage(data=data, ext=ext, page=page_num, index=img_index, width=w, height=h)

    doc.close()


def save_images_from_pdf(pdf_path: Path, out_dir: Path) -> list[Path]:
    """
    Extract and save all qualifying images from *pdf_path* into *out_dir*.

    Returns list of saved file paths.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    stem = pdf_path.stem

    for img in extract_images_from_pdf(pdf_path):
        fname = f"{stem}_p{img.page:03d}_i{img.index:02d}.{img.ext}"
        dest = out_dir / fname
        dest.write_bytes(img.data)
        saved.append(dest)
        logger.debug("Saved PDF image: %s (%dx%d)", dest.name, img.width, img.height)

    logger.info("pdf_fetcher: %d images extracted from %s", len(saved), pdf_path.name)
    return saved
