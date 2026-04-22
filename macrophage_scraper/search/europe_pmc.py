"""
search/europe_pmc.py — Europe PMC REST API search (open-access only).

Used as a supplement to PubMed to catch papers not in PMC OA.
Requires: pip install pyeuropepmc
"""

import logging
import time
from typing import Optional

import requests

logger = logging.getLogger(__name__)

EPMC_BASE = "https://europepmc.org/webservices/rest"
_PAGE_SIZE = 100
_DELAY = 0.5   # seconds between pages


def _build_query(keywords: list[str]) -> str:
    terms = " OR ".join(f'"{k}"' for k in keywords)
    return f"({terms}) AND (HAS_FT:Y) AND (OPEN_ACCESS:Y)"


def _parse_article(art: dict) -> Optional[dict]:
    authors_raw = art.get("authorString", "")
    authors = [a.strip() for a in authors_raw.split(",") if a.strip()]
    pmcid = art.get("pmcid") or art.get("fullTextIdList", {}).get("fullTextId", [{}])[0].get("value")
    pmid = art.get("pmid", "")
    doi = art.get("doi")
    title = art.get("title", "")
    journal = art.get("journalTitle", "")
    year_str = art.get("pubYear", "")

    if not pmcid:
        return None

    first_author = authors[0].split(" ")[0] if authors else "Unknown"
    et_al = " et al." if len(authors) > 1 else ""
    citation = f"{first_author}{et_al} ({year_str}). {title}. {journal}."

    return {
        "pmcid": pmcid if pmcid.startswith("PMC") else f"PMC{pmcid}",
        "pmid": str(pmid),
        "doi": doi or None,
        "title": title,
        "journal": journal,
        "authors": authors,
        "year": int(year_str) if str(year_str).isdigit() else None,
        "citation_formatted": citation,
        "source_db": "europepmc",
    }


def search(keywords: list[str], max_results: int = 2000) -> list[dict]:
    """
    Search Europe PMC for open-access macrophage papers.

    Args:
        keywords:    List of search terms (OR-joined).
        max_results: Maximum number of papers to return.

    Returns:
        List of paper dicts ready for upsert_paper().
    """
    query = _build_query(keywords)
    papers: list[dict] = []
    cursor_mark = "*"

    while len(papers) < max_results:
        params = {
            "query": query,
            "resultType": "core",
            "pageSize": min(_PAGE_SIZE, max_results - len(papers)),
            "format": "json",
            "cursorMark": cursor_mark,
        }
        resp = requests.get(f"{EPMC_BASE}/search", params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        results = data.get("resultList", {}).get("result", [])
        if not results:
            break

        for art in results:
            parsed = _parse_article(art)
            if parsed:
                papers.append(parsed)

        next_cursor = data.get("nextCursorMark")
        if not next_cursor or next_cursor == cursor_mark:
            break
        cursor_mark = next_cursor
        time.sleep(_DELAY)

    logger.info("europe_pmc: returning %d papers", len(papers))
    return papers
