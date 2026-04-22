"""
fetch/pmc_fetcher.py — Download and unpack PMC Open Access article packages.

Strategy:
  1. Download oa_file_list.csv from the PMC FTP to build a PMCID → tar.gz path map.
  2. For each PMCID, download the .tar.gz, extract to data/raw/<PMCID>/.
  3. Return the list of extracted directories for the XML parser to process.

PMC FTP: https://ftp.ncbi.nlm.nih.gov/pub/pmc/
"""

import csv
import io
import logging
import tarfile
import time
from pathlib import Path
from typing import Optional

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from config import MAX_RETRIES, PMC_FTP_BASE, PMC_FTP_FILE_LIST, RAW_DIR, REQUEST_TIMEOUT

logger = logging.getLogger(__name__)

_FILE_LIST_CACHE = RAW_DIR / "_oa_file_list.csv"


def _download_file_list() -> dict[str, str]:
    """
    Download the PMC OA file list CSV and parse into {PMCID: ftp_path} dict.
    CSV columns: File,Article Citation,Accession ID,Last Updated (YYYY-MM-DD UTC),PMID,License
    Cached locally to avoid re-downloading on every run.
    """
    if _FILE_LIST_CACHE.exists():
        logger.info("Using cached OA file list at %s", _FILE_LIST_CACHE)
    else:
        logger.info("Downloading PMC OA file list (this may take a moment)…")
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        resp = requests.get(PMC_FTP_FILE_LIST, timeout=120, stream=True)
        resp.raise_for_status()
        with open(_FILE_LIST_CACHE, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1 << 16):
                f.write(chunk)
        logger.info("Saved OA file list to %s", _FILE_LIST_CACHE)

    mapping: dict[str, str] = {}
    with open(_FILE_LIST_CACHE, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader, None)  # skip header
        for row in reader:
            if len(row) < 3:
                continue
            ftp_path, _citation, accession = row[0], row[1], row[2]
            pmcid = accession.strip()
            if pmcid:
                mapping[pmcid] = ftp_path.strip()
    logger.info("OA file list loaded: %d packages indexed", len(mapping))
    return mapping


@retry(stop=stop_after_attempt(MAX_RETRIES), wait=wait_exponential(min=2, max=30))
def _download_package(ftp_path: str, dest_dir: Path) -> bool:
    """Download and unpack a single PMC .tar.gz package."""
    url = PMC_FTP_BASE + ftp_path
    dest_dir.mkdir(parents=True, exist_ok=True)

    resp = requests.get(url, timeout=REQUEST_TIMEOUT, stream=True)
    if resp.status_code == 404:
        logger.warning("Package not found: %s", url)
        return False
    resp.raise_for_status()

    raw_bytes = io.BytesIO(resp.content)
    with tarfile.open(fileobj=raw_bytes, mode="r:gz") as tar:
        # Safety: strip any absolute paths / path traversal
        safe_members = [m for m in tar.getmembers() if not m.name.startswith("/")]
        tar.extractall(path=dest_dir, members=safe_members)

    logger.debug("Extracted %s → %s", ftp_path, dest_dir)
    return True


def fetch_articles(pmcids: list[str], delay: float = 0.5) -> list[Path]:
    """
    Download and extract PMC packages for the given PMCID list.

    Args:
        pmcids: List of PMC IDs (with or without "PMC" prefix).
        delay:  Seconds to sleep between downloads (be polite to NCBI).

    Returns:
        List of Path objects pointing to extracted article directories.
    """
    file_map = _download_file_list()
    extracted_dirs: list[Path] = []

    for raw_id in pmcids:
        pmcid = raw_id if raw_id.startswith("PMC") else f"PMC{raw_id}"
        dest_dir = RAW_DIR / pmcid

        if dest_dir.exists() and any(dest_dir.iterdir()):
            logger.debug("%s already extracted, skipping download", pmcid)
            extracted_dirs.append(dest_dir)
            continue

        ftp_path = file_map.get(pmcid)
        if not ftp_path:
            logger.warning("%s not in OA file list; may not be open access", pmcid)
            continue

        ok = _download_package(ftp_path, dest_dir)
        if ok:
            extracted_dirs.append(dest_dir)
        time.sleep(delay)

    logger.info("fetch_articles: %d/%d packages extracted", len(extracted_dirs), len(pmcids))
    return extracted_dirs


def find_nxml(article_dir: Path) -> Optional[Path]:
    """Return the first .nxml or .xml file found in an extracted article dir."""
    for ext in ("*.nxml", "*.xml"):
        matches = list(article_dir.rglob(ext))
        if matches:
            return matches[0]
    return None


def list_image_files(article_dir: Path) -> list[Path]:
    """Return all image files in an extracted article directory."""
    extensions = {".jpg", ".jpeg", ".gif", ".png", ".tif", ".tiff"}
    return [p for p in article_dir.rglob("*") if p.suffix.lower() in extensions]
