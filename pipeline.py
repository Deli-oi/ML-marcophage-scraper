"""
pipeline.py — Main orchestration script for the Macrophage Image Scraper.

Usage:
    python pipeline.py                    # Full run with default PMC query
    python pipeline.py --limit 50         # Process only first 50 papers (dev/test)
    python pipeline.py --brief-only       # Only fetch the brief's Springer articles
    python pipeline.py --metadata-only    # Re-run rule-based extraction on existing images

Steps:
  1. Search   — PubMed Central + Europe PMC + Springer
  2. Fetch    — Download PMC FTP packages (or HTML scrape for non-PMC articles)
  3. Extract  — Parse JATS XML for figures + captions
  4. Filter   — Drop non-macrophage captions (keyword pre-filter)
  5. Metadata — Rule-based regex parser extracts structured metadata from captions
  6. Store    — Write everything to SQLite
"""

import argparse
import logging
import shutil
import sys
from pathlib import Path

from tqdm import tqdm

import config
from database.db_manager import (
    count_macrophage_images,
    ensure_db,
    get_session,
    images_needing_metadata,
    insert_metadata,
    upsert_image,
    upsert_paper,
)
from extract.caption_filter import passes_filter
from extract.metadata_extractor import extract_metadata
from extract.xml_parser import parse_article_xml
from fetch.html_fetcher import scrape_article_figures
from fetch.pdf_fetcher import save_images_from_pdf
from fetch.pmc_fetcher import fetch_articles, find_nxml, list_image_files
from search import europe_pmc, pubmed_search, springer_search

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(config.DATA_DIR / "scraper.log"),
    ],
)
logger = logging.getLogger("pipeline")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _copy_image(src: Path, pmcid: str, label: str, ext: str) -> Path:
    """Copy an extracted image to the canonical images directory."""
    safe_label = label.replace(" ", "_").replace(".", "").replace("/", "-")
    dest_dir = config.IMAGE_DIR / pmcid
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{safe_label}.{ext}"
    if src != dest:
        shutil.copy2(src, dest)
    return dest


# ── Stage 1: Search ───────────────────────────────────────────────────────────

def stage_search(args) -> list[dict]:
    papers: list[dict] = []

    if not args.brief_only:
        logger.info("=== Stage 1a: PubMed Central search ===")
        pmc_papers = pubmed_search.search(max_results=args.limit or 5000)
        papers.extend(pmc_papers)

        logger.info("=== Stage 1b: Europe PMC search ===")
        epmc_papers = europe_pmc.search(
            keywords=config.MACROPHAGE_KEYWORDS,
            max_results=min(args.limit or 2000, 2000),
        )
        papers.extend(epmc_papers)

        logger.info("=== Stage 1c: Springer keyword search ===")
        springer_papers = springer_search.search(
            query="macrophage microscopy fluorescence",
            max_results=min(args.limit or 500, 500),
        )
        papers.extend(springer_papers)

    logger.info("=== Stage 1d: Fetching brief-specific Springer articles ===")
    brief_papers = springer_search.fetch_brief_articles()
    papers.extend(brief_papers)

    # Dedup by DOI
    seen_dois: set[str] = set()
    unique: list[dict] = []
    for p in papers:
        key = p.get("doi") or p.get("pmcid") or p.get("title", "")
        if key and key not in seen_dois:
            seen_dois.add(key)
            unique.append(p)

    logger.info("Stage 1 complete: %d unique papers", len(unique))
    return unique


# ── Stage 2 + 3: Fetch & Extract ─────────────────────────────────────────────

def stage_fetch_and_extract(papers: list[dict], args) -> list[dict]:
    """
    For each paper, fetch the article content and extract figure records.

    Returns list of figure dicts enriched with paper metadata.
    """
    # Collect PMCIDs for bulk FTP download
    pmc_papers = [p for p in papers if p.get("pmcid")]
    pmcids = [p["pmcid"] for p in pmc_papers]

    if not args.brief_only and pmcids:
        logger.info("=== Stage 2: Downloading %d PMC packages ===", len(pmcids))
        fetch_articles(pmcids)

    all_figures: list[dict] = []

    for paper in tqdm(papers, desc="Extracting figures"):
        pmcid = paper.get("pmcid", "")
        doi = paper.get("doi", "")
        springer_url = paper.get("springer_url")

        figures_for_paper: list[dict] = []

        # Path A: PMC XML package
        if pmcid:
            article_dir = config.RAW_DIR / pmcid
            if article_dir.exists():
                xml_path = find_nxml(article_dir)
                if xml_path:
                    fig_records = parse_article_xml(xml_path)
                    for rec in fig_records:
                        if rec.file_path:
                            ext = rec.file_path.suffix.lstrip(".")
                            dest = _copy_image(rec.file_path, pmcid, rec.label, ext)
                        else:
                            dest = None
                        figures_for_paper.append({
                            "figure_label": rec.label,
                            "caption": rec.caption,
                            "file_path": str(dest) if dest else None,
                            "source_url": None,
                            "is_supplementary": rec.is_supplementary,
                            "format": rec.file_path.suffix.lstrip(".").lower() if rec.file_path else None,
                            "title": paper.get("title", ""),
                        })

        # Path B: Springer/publisher HTML scraping
        if not figures_for_paper and springer_url:
            out_dir = config.RAW_DIR / (pmcid or doi.replace("/", "_") or "unknown")
            scraped = scrape_article_figures(springer_url, out_dir)
            for f in scraped:
                f["title"] = paper.get("title", "")
                figures_for_paper.append(f)

        for fig in figures_for_paper:
            fig["paper"] = paper

        all_figures.extend(figures_for_paper)

    logger.info("Stage 2+3 complete: %d total figures extracted", len(all_figures))
    return all_figures


# ── Stage 4: Caption Filter ───────────────────────────────────────────────────

def stage_filter(figures: list[dict]) -> list[dict]:
    logger.info("=== Stage 4: Caption keyword filter ===")
    filtered = [
        f for f in figures
        if passes_filter(f.get("caption", ""), f.get("figure_label", ""))
    ]
    logger.info(
        "Stage 4 complete: %d/%d figures passed keyword filter",
        len(filtered), len(figures),
    )
    return filtered


# ── Stage 5 + 6: Metadata Extraction & DB Storage ────────────────────────────

def stage_store(figures: list[dict]):
    logger.info("=== Stage 5+6: Metadata extraction + DB storage ===")
    ensure_db()

    with get_session() as session:
        for fig in tqdm(figures, desc="Extracting metadata + storing"):
            paper_data = fig.get("paper", {})
            paper = upsert_paper(session, paper_data)

            # Build image_data dict for DB
            fp = fig.get("file_path")
            if fp:
                p = Path(fp)
                width, height = None, None
                try:
                    from PIL import Image as PILImage
                    with PILImage.open(fp) as im:
                        width, height = im.size
                except Exception:
                    pass
                fmt = p.suffix.lstrip(".").lower()
                rel_path = str(p.relative_to(config.BASE_DIR)) if p.is_absolute() else fp
            else:
                fmt = fig.get("format")
                rel_path = None
                width = height = None

            image_data = {
                "file_path": rel_path,
                "figure_label": fig.get("figure_label", ""),
                "caption": fig.get("caption", ""),
                "source_url": fig.get("source_url"),
                "is_supplementary": fig.get("is_supplementary", False),
                "width_px": width,
                "height_px": height,
                "format": fmt,
                "raw_filename": Path(fp).name if fp else None,
            }
            image = upsert_image(session, paper, image_data)
            if image is None:
                continue

            # Rule-based metadata extraction
            meta = extract_metadata(
                caption=fig.get("caption", ""),
                title=paper_data.get("title", ""),
                label=fig.get("figure_label", ""),
            )
            if meta:
                insert_metadata(session, image, meta)

    with get_session() as session:
        total = count_macrophage_images(session)
    logger.info("Stage 5+6 complete. Confirmed macrophage images in DB: %d", total)


# ── Metadata-only mode ────────────────────────────────────────────────────────

def stage_metadata_only():
    """Re-run rule-based extraction on all Images that have no MacrophageMetadata yet."""
    logger.info("=== Metadata-only mode: filling in missing metadata ===")
    ensure_db()

    with get_session() as session:
        images = images_needing_metadata(session)
        logger.info("%d images need metadata extraction", len(images))
        for img in tqdm(images, desc="Extracting metadata"):
            paper_title = img.paper.title if img.paper else ""
            meta = extract_metadata(
                caption=img.caption or "",
                title=paper_title,
                label=img.figure_label or "",
            )
            if meta:
                insert_metadata(session, img, meta)

    with get_session() as session:
        total = count_macrophage_images(session)
    logger.info("Metadata-only run complete. Confirmed macrophage images: %d", total)


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Macrophage image scraper")
    parser.add_argument("--limit", type=int, default=0,
                        help="Max papers to process (0 = no limit)")
    parser.add_argument("--brief-only", action="store_true",
                        help="Only fetch the 4 articles listed in the project brief")
    parser.add_argument("--metadata-only", action="store_true",
                        help="Skip scraping; re-run rule-based extraction on existing images")
    args = parser.parse_args()

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)

    if args.metadata_only:
        stage_metadata_only()
        return

    papers = stage_search(args)
    if args.limit:
        papers = papers[: args.limit]

    figures = stage_fetch_and_extract(papers, args)
    filtered = stage_filter(figures)
    stage_store(filtered)

    logger.info("Pipeline complete.")


if __name__ == "__main__":
    main()
