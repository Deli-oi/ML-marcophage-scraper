"""
search/springer_search.py — Springer Nature Open Access API search.

Also handles direct lookup of specific Springer article URLs (as provided
in the brief) so we can pull those articles regardless of keyword search.

Requires: pip install sprynger
API key: free at https://dev.springernature.com/
"""

import logging
import re
import time
from typing import Optional

import requests

from config import SPRINGER_API_KEY

logger = logging.getLogger(__name__)

SPRINGER_API_BASE = "https://api.springernature.com/openaccess/json"
_DELAY = 0.25


def _parse_record(rec: dict) -> Optional[dict]:
    doi = rec.get("doi")
    title = rec.get("title", "")
    journal = rec.get("publicationName", "")
    year_str = rec.get("publicationDate", "")[:4]
    creators = rec.get("creators", [])
    authors = [c.get("creator", "") for c in creators]
    pmcid = None   # Springer articles may not have PMCID

    # Try to find a PMCID in identifiers
    for ident in rec.get("identifier", "").split(";"):
        if "PMC" in ident:
            pmcid = ident.strip()

    first_author = authors[0].split(",")[0] if authors else "Unknown"
    et_al = " et al." if len(authors) > 1 else ""
    citation = f"{first_author}{et_al} ({year_str}). {title}. {journal}."

    return {
        "pmcid": pmcid,
        "pmid": None,
        "doi": doi or None,
        "title": title,
        "journal": journal,
        "authors": authors,
        "year": int(year_str) if year_str.isdigit() else None,
        "citation_formatted": citation,
        "source_db": "springer",
        "springer_url": rec.get("url", [{}])[0].get("value") if rec.get("url") else None,
    }


def search(query: str, max_results: int = 500) -> list[dict]:
    """
    Search Springer Nature open access for macrophage articles.

    Args:
        query:       Free-text search query.
        max_results: Maximum results to return.

    Returns:
        List of paper dicts.
    """
    if not SPRINGER_API_KEY:
        logger.warning("SPRINGER_API_KEY not set; skipping Springer search")
        return []

    papers: list[dict] = []
    page_size = 50
    start = 1

    while len(papers) < max_results:
        params = {
            "q": query,
            "api_key": SPRINGER_API_KEY,
            "s": start,
            "p": min(page_size, max_results - len(papers)),
        }
        resp = requests.get(SPRINGER_API_BASE, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        records = data.get("records", [])
        if not records:
            break

        for rec in records:
            parsed = _parse_record(rec)
            if parsed:
                papers.append(parsed)

        total = int(data.get("result", [{}])[0].get("total", 0))
        start += page_size
        if start > total:
            break
        time.sleep(_DELAY)

    logger.info("springer_search: returning %d papers", len(papers))
    return papers


def lookup_doi_from_url(springer_url: str) -> Optional[str]:
    """Extract DOI from a Springer article URL (e.g. link.springer.com/article/10.1186/...)."""
    match = re.search(r"(10\.\d{4,}/[^\s?#]+)", springer_url)
    return match.group(1) if match else None


def lookup_article_by_doi(doi: str) -> Optional[dict]:
    """
    Directly retrieve a Springer article record by DOI.

    Useful for the specific article URLs provided in the project brief.
    """
    if not SPRINGER_API_KEY:
        logger.warning("SPRINGER_API_KEY not set")
        return None

    params = {"q": f"doi:{doi}", "api_key": SPRINGER_API_KEY, "p": 1}
    resp = requests.get(SPRINGER_API_BASE, params=params, timeout=30)
    resp.raise_for_status()
    records = resp.json().get("records", [])
    return _parse_record(records[0]) if records else None


# Brief-specified Springer article DOIs
BRIEF_ARTICLE_URLS = [
    "https://link.springer.com/article/10.1186/s12964-025-02578-1",
    "https://link.springer.com/article/10.1186/s12964-025-02631-z",
    "https://link.springer.com/article/10.1186/s12903-025-07552-4",
    "https://link.springer.com/article/10.1186/s12645-025-00357-8",
]


def fetch_brief_articles() -> list[dict]:
    """Fetch the specific articles listed in the project brief."""
    papers = []
    for url in BRIEF_ARTICLE_URLS:
        doi = lookup_doi_from_url(url)
        if not doi:
            logger.warning("Could not extract DOI from %s", url)
            continue
        record = lookup_article_by_doi(doi)
        if record:
            record["springer_url"] = url
            papers.append(record)
            logger.info("Fetched brief article: %s", doi)
        time.sleep(_DELAY)
    return papers
