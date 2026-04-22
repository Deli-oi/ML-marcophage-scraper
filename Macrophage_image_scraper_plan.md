# Macrophage Image Scraper — Project Plan

## Goal

Data-mine academic papers for macrophage microscopy images to build a training database for an ML model classifying macrophage phenotypes (M0, M1, M2 subtypes).

Each image in the database is linked to full citation info and structured experimental metadata: donor species, tissue source, treatment, stain targets, microscopy type, and more.

---

## Project Location

`C:\Users\dalele\Downloads\macrophage_scraper\`

---

## Architecture

```
macrophage_scraper/
├── config.py                  — API keys, keyword lists, paths
├── pipeline.py                — Main orchestration (run this)
├── search/
│   ├── pubmed_search.py       — PubMed Central (Biopython Entrez)
│   ├── europe_pmc.py          — Europe PMC REST API
│   └── springer_search.py    — Springer Nature API + brief article lookup
├── fetch/
│   ├── pmc_fetcher.py         — PMC FTP .tar.gz download + extraction
│   ├── pdf_fetcher.py         — PyMuPDF image extraction from PDFs
│   └── html_fetcher.py       — Playwright HTML scraping for publisher pages
├── extract/
│   ├── xml_parser.py          — JATS XML → figure label/caption/image path
│   ├── caption_filter.py      — Keyword pre-filter (drops non-macro figures)
│   └── metadata_extractor.py — Rule-based regex → structured JSON metadata
├── database/
│   ├── schema.py              — SQLAlchemy ORM (papers / images / macrophage_metadata)
│   └── db_manager.py         — Insert helpers with dedup
└── data/
    ├── macrophages.db         — SQLite database (auto-created)
    ├── raw/                   — Downloaded PMC article packages
    └── images/                — Final extracted figure images
```

---

## Data Sources

| Source | What it provides | Auth needed |
|---|---|---|
| **PubMed Central FTP** | Open-access full-text XML + images bundled in .tar.gz | Free NCBI API key |
| **Europe PMC** | Broader OA coverage, supplementary file listing | None |
| **Springer Nature API** | Open-access Springer articles (incl. the 4 brief URLs) | Free API key |
| **Elsevier/Scopus** | Wider search via RPI institutional access | RPI inst. token |
| **BBBC020** | Pre-labeled murine BMDM images (direct download) | None |

---

## Pipeline Stages

1. **Search** — query PubMed Central, Europe PMC, Springer with macrophage + microscopy keywords
2. **Fetch** — download PMC .tar.gz packages via FTP; HTML-scrape Springer/Elsevier pages with Playwright
3. **Extract** — parse JATS XML for `<fig>` elements (label + caption + image file)
4. **Filter** — keyword pre-filter drops western blots, flow cytometry graphs, etc.
5. **Metadata** — Rule-based regex parser extracts structured metadata from each caption (donor, treatment, stain, phenotype)
6. **Store** — SQLite database via SQLAlchemy (papers → images → macrophage_metadata)

---

## Database Schema

```sql
papers             — id, pmcid, doi, title, journal, authors, year, citation
images             — id, paper_id, file_path, figure_label, caption,
                     is_supplementary, width_px, height_px, format
macrophage_metadata — id, image_id, microscopy_type, donor_species,
                      tissue_source, macrophage_phenotype, treatment,
                      stain_targets, donor_age, confidence_score, ...
```

---

## Setup

```bash
# 1. Install dependencies
cd macrophage_scraper
pip install -r requirements.txt
playwright install chromium

# 2. Set API keys (all free — no paid services required)
copy .env.example .env
# Edit .env with your keys (see README for registration links)

# 3. Quick smoke test (only the 4 brief articles + 50 PMC papers)
python pipeline.py --brief-only
python pipeline.py --limit 50

# 4. Full run
python pipeline.py
```

---

## Key Search Keywords

`macrophage`, `BMDM`, `bone-marrow derived macrophage`, `alveolar macrophage`,
`M1`, `M2`, `M0`, `IL-4`, `LPS`, `macrophage polarization`, `macrophage morphology`,
`morphodynamics`, `buffy coat`, `macrophage migration`, `pro-inflammatory`,
`anti-inflammatory`, `macrophage motility`

---

## Metadata Fields Collected Per Image

- Microscopy type (fluorescence / confocal / bright-field / electron / TIRF / …)
- Donor species (mouse / human / rat / IPSC)
- Tissue source (bone-marrow / liver / alveolar / buffy-coat / peritoneal / …)
- Macrophage phenotype (M0 / M1 / M2 / M2a / M2b / M2c)
- Treatment + dose + incubation time
- Stain targets (e.g. CD14, DAPI, F-actin/phalloidin)
- Wildtype or transgenic (transgene name if applicable)
- Donor age
- Full paper citation (authors, year, title, journal, DOI)
- Is supplementary figure?
- Extraction method (rule-based regex)

---

## Verification Checklist

- [ ] `python pipeline.py --brief-only` runs without errors
- [ ] `data/images/` contains downloaded figure files
- [ ] `data/macrophages.db` has rows in all 3 tables
- [ ] Run: `sqlite3 data/macrophages.db "SELECT COUNT(*) FROM macrophage_metadata WHERE is_macrophage_image=1;"`
- [ ] Manually spot-check 5 images against their DB records
- [ ] Re-run pipeline — no duplicate entries created
