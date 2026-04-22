"""
config.py — Central configuration for the Macrophage Image Scraper.

Fill in your API keys before running. NCBI and Springer keys are free;
Elsevier requires institutional access (RPI library portal or dev.elsevier.com).
No LLM/AI is used — metadata is extracted with rule-based regex parsing.
"""

import os
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"       # downloaded article packages (.tar.gz unpacked)
IMAGE_DIR = DATA_DIR / "images"  # final extracted figure images
DB_PATH = DATA_DIR / "macrophages.db"

# ── API Keys ─────────────────────────────────────────────────────────────────
# NCBI: register free at https://www.ncbi.nlm.nih.gov/account/
NCBI_API_KEY = os.getenv("NCBI_API_KEY", "")
NCBI_EMAIL = os.getenv("NCBI_EMAIL", "dalele@rpi.edu")

# Springer Nature: free at https://dev.springernature.com/
SPRINGER_API_KEY = os.getenv("SPRINGER_API_KEY", "")

# Elsevier: get from dev.elsevier.com; institution token from RPI library
ELSEVIER_API_KEY = os.getenv("ELSEVIER_API_KEY", "")
ELSEVIER_INST_TOKEN = os.getenv("ELSEVIER_INST_TOKEN", "")

# ── Search Configuration ─────────────────────────────────────────────────────
# Primary PubMed Central query (MeSH + free-text + open-access filter)
PMC_QUERY = (
    '(macrophage[MeSH] OR BMDM OR "alveolar macrophage"'
    ' OR "bone marrow derived macrophage" OR "bone-marrow-derived macrophage")'
    " AND (microscopy[MeSH] OR fluorescence OR confocal"
    ' OR "bright field" OR brightfield OR "phase contrast" OR electron)'
    " AND free fulltext[filter]"
)

# Keywords used to pre-filter figure captions
MACROPHAGE_KEYWORDS = [
    "macrophage", "BMDM", "bone marrow derived", "bone-marrow-derived",
    "alveolar macrophage", "macrophage polarization", "macrophage morphology",
    "M1 macrophage", "M2 macrophage", "M0 macrophage",
    "IL-4", "LPS", "buffy coat", "macrophage motility",
    "macrophage migration", "morphodynamics", "morphokinetics",
    "pro-inflammatory", "anti-inflammatory", "macrophage activation",
    "peritoneal macrophage", "kupffer", "microglia", "monocyte-derived",
]

# Additional terms to narrow to microscopy figures
MICROSCOPY_KEYWORDS = [
    "microscopy", "microscope", "fluorescence", "confocal", "TIRF",
    "bright field", "brightfield", "phase contrast", "electron microscopy",
    "SEM", "TEM", "STED", "super-resolution", "live imaging",
    "immunofluorescence", "IF", "staining", "DAPI", "phalloidin",
]

# ── Rate Limits ───────────────────────────────────────────────────────────────
NCBI_REQUESTS_PER_SEC = 10 if NCBI_API_KEY else 3
SPRINGER_REQUESTS_PER_SEC = 5
ELSEVIER_REQUESTS_PER_SEC = 2   # conservative for institutional access

# ── Fetch Settings ────────────────────────────────────────────────────────────
PMC_FTP_BASE = "https://ftp.ncbi.nlm.nih.gov/pub/pmc/"
PMC_FTP_FILE_LIST = PMC_FTP_BASE + "oa_file_list.csv"
REQUEST_TIMEOUT = 30   # seconds
MAX_RETRIES = 4

