"""
search/pubmed_search.py — Search PubMed Central for open-access macrophage papers.

Uses Biopython's Entrez wrapper with history-based paging so we can retrieve
tens of thousands of results without hitting the 10,000-record limit per call.

Returns a list of dicts with keys: pmcid, pmid, doi, title, journal, authors, year,
citation_formatted, source_db.
"""

import logging
import time
from typing import Generator

from Bio import Entrez

from config import NCBI_API_KEY, NCBI_EMAIL, NCBI_REQUESTS_PER_SEC, PMC_QUERY

logger = logging.getLogger(__name__)

Entrez.email = NCBI_EMAIL
if NCBI_API_KEY:
    Entrez.api_key = NCBI_API_KEY

_DELAY = 1.0 / NCBI_REQUESTS_PER_SEC   # seconds between requests


def _search_pmc(query: str, batch_size: int = 500) -> list[str]:
    """Return all PMC IDs matching *query* using ESearch + history."""
    handle = Entrez.esearch(
        db="pmc", term=query, usehistory="y", retmax=0
    )
    results = Entrez.read(handle)
    handle.close()

    total = int(results["Count"])
    webenv = results["WebEnv"]
    query_key = results["QueryKey"]
    logger.info("PMC search: %d articles found", total)

    ids: list[str] = []
    for start in range(0, total, batch_size):
        time.sleep(_DELAY)
        handle = Entrez.esearch(
            db="pmc", term=query, usehistory="y",
            WebEnv=webenv, query_key=query_key,
            retstart=start, retmax=batch_size,
        )
        batch = Entrez.read(handle)
        handle.close()
        ids.extend(batch["IdList"])
        logger.debug("Retrieved IDs %d–%d", start, start + len(batch["IdList"]))

    return ids


def _fetch_summaries(pmc_ids: list[str], batch_size: int = 200) -> list[dict]:
    """Fetch ESummary records for a list of PMC IDs; return parsed dicts."""
    records = []
    for start in range(0, len(pmc_ids), batch_size):
        chunk = pmc_ids[start: start + batch_size]
        time.sleep(_DELAY)
        handle = Entrez.esummary(db="pmc", id=",".join(chunk), retmode="xml")
        summaries = Entrez.read(handle)
        handle.close()
        records.extend(summaries)
        logger.debug("Fetched summaries %d–%d", start, start + len(chunk))
    return records


def _parse_summary(rec) -> dict:
    """Convert an ESummary record to a normalised paper dict."""
    authors = [str(a) for a in rec.get("AuthorList", [])]
    year = str(rec.get("PubDate", ""))[:4]
    title = str(rec.get("Title", ""))
    journal = str(rec.get("FullJournalName", "") or rec.get("Source", ""))
    pmcid = "PMC" + str(rec.get("Id", ""))
    pmid = str(rec.get("ArticleIds", {}).get("pubmed", ""))
    doi = str(rec.get("DOI", "") or rec.get("doi", ""))

    # Build a short citation string
    first_author = authors[0].split(" ")[0] if authors else "Unknown"
    et_al = " et al." if len(authors) > 1 else ""
    citation = f"{first_author}{et_al} ({year}). {title}. {journal}."

    return {
        "pmcid": pmcid,
        "pmid": pmid,
        "doi": doi or None,
        "title": title,
        "journal": journal,
        "authors": authors,
        "year": int(year) if year.isdigit() else None,
        "citation_formatted": citation,
        "source_db": "pmc",
    }


def search(query: str = PMC_QUERY, max_results: int = 5000) -> list[dict]:
    """
    Run a PubMed Central search and return paper metadata dicts.

    Args:
        query:       NCBI Entrez query string (defaults to the macrophage query).
        max_results: Cap the number of results returned.

    Returns:
        List of paper dicts ready for upsert_paper().
    """
    ids = _search_pmc(query)
    if max_results:
        ids = ids[:max_results]

    summaries = _fetch_summaries(ids)
    papers = [_parse_summary(s) for s in summaries]
    logger.info("pubmed_search: returning %d papers", len(papers))
    return papers
