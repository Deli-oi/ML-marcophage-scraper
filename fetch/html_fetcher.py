"""
fetch/html_fetcher.py — Scrape article figures from publisher HTML pages using Playwright.

Used when:
  - The article is not in PMC OA (no FTP package available).
  - Supplementary figures are only listed in HTML, not the XML.
  - Direct Springer/Elsevier HTML pages need to be scraped.

Requires: pip install playwright && playwright install chromium
"""

import logging
import re
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests

logger = logging.getLogger(__name__)

# Minimum image size to consider (skip thumbnails/icons)
MIN_WIDTH = 200
MIN_HEIGHT = 200


def _is_figure_url(src: str) -> bool:
    """Heuristic: does the src look like a figure rather than a logo/icon?"""
    lower = src.lower()
    return any(kw in lower for kw in ["fig", "figure", "supp", "supplement", "image", "graph"])


def _download_image(url: str, dest: Path, session: requests.Session) -> Optional[Path]:
    try:
        resp = session.get(url, timeout=20, stream=True)
        resp.raise_for_status()
        ctype = resp.headers.get("Content-Type", "")
        if "image" not in ctype and "octet-stream" not in ctype:
            return None
        dest.write_bytes(resp.content)
        return dest
    except Exception as exc:
        logger.debug("Failed to download %s: %s", url, exc)
        return None


def scrape_article_figures(article_url: str, out_dir: Path, headless: bool = True) -> list[dict]:
    """
    Open *article_url* in a headless browser, find all figure images,
    download them to *out_dir*, and return metadata dicts.

    Returns list of dicts: {file_path, figure_label, caption, source_url, is_supplementary}
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    figures: list[dict] = []
    session = requests.Session()
    session.headers.update({"User-Agent": "MacrophageImageScraper/1.0 (research; dalele@rpi.edu)"})

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        page = browser.new_page()
        page.set_extra_http_headers({"User-Agent": "MacrophageImageScraper/1.0 (research; dalele@rpi.edu)"})

        try:
            page.goto(article_url, wait_until="networkidle", timeout=30_000)
        except Exception as exc:
            logger.warning("Failed to load %s: %s", article_url, exc)
            browser.close()
            return []

        # ── Springer figure layout ────────────────────────────────────────────
        # Figures are in <figure> elements with <figcaption>
        fig_elements = page.query_selector_all("figure")
        for i, fig in enumerate(fig_elements):
            caption_el = fig.query_selector("figcaption")
            caption = caption_el.inner_text() if caption_el else ""

            img_el = fig.query_selector("img")
            if not img_el:
                continue

            src = img_el.get_attribute("src") or img_el.get_attribute("data-src") or ""
            if not src:
                continue

            # Try to get full-resolution version (Springer uses ?w=NNN suffixes)
            full_src = re.sub(r"\?.*$", "", src)  # strip query params
            abs_src = urljoin(article_url, full_src)

            # Determine figure label from caption
            label_match = re.match(r"(Fig(?:ure)?\.?\s*\w+|Supplementary\s+\w+)", caption, re.I)
            label = label_match.group(0) if label_match else f"fig_{i+1}"
            is_supp = bool(re.search(r"supplementar", caption, re.I))

            ext = Path(urlparse(abs_src).path).suffix.lstrip(".") or "jpg"
            fname = f"{label.replace(' ', '_').replace('.', '')}.{ext}"
            dest = out_dir / fname

            saved = _download_image(abs_src, dest, session)
            if saved:
                figures.append({
                    "file_path": str(saved),
                    "figure_label": label,
                    "caption": caption,
                    "source_url": abs_src,
                    "is_supplementary": is_supp,
                })

        # ── Supplementary figures (often on a separate tab/section) ───────────
        supp_links = page.query_selector_all("a[href*='supplementary'], a[href*='supplement']")
        for link in supp_links[:5]:   # limit to avoid runaway
            href = link.get_attribute("href")
            if not href:
                continue
            supp_url = urljoin(article_url, href)
            try:
                page.goto(supp_url, wait_until="networkidle", timeout=20_000)
                supp_figs = page.query_selector_all("figure, img[src*='fig'], img[src*='supp']")
                for j, el in enumerate(supp_figs):
                    src = el.get_attribute("src") or el.get_attribute("data-src") or ""
                    if not src:
                        continue
                    abs_src = urljoin(supp_url, src)
                    ext = Path(urlparse(abs_src).path).suffix.lstrip(".") or "jpg"
                    fname = f"supp_{j+1}.{ext}"
                    dest = out_dir / fname
                    saved = _download_image(abs_src, dest, session)
                    if saved:
                        figures.append({
                            "file_path": str(saved),
                            "figure_label": f"Supplementary Fig. {j+1}",
                            "caption": "",
                            "source_url": abs_src,
                            "is_supplementary": True,
                        })
            except Exception as exc:
                logger.debug("Supplementary page error (%s): %s", supp_url, exc)

        browser.close()

    logger.info("html_fetcher: %d figures scraped from %s", len(figures), article_url)
    return figures
