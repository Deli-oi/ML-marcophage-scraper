"""
database/db_manager.py — Insert/query helpers with deduplication.
"""

import json
import logging
from contextlib import contextmanager
from typing import Optional

from sqlalchemy.orm import Session

from database.schema import Image, MacrophageMetadata, Paper, SessionLocal, init_db

logger = logging.getLogger(__name__)


@contextmanager
def get_session():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ensure_db():
    """Initialize DB on first run."""
    init_db()


# ── Papers ────────────────────────────────────────────────────────────────────

def upsert_paper(session: Session, paper_data: dict) -> Paper:
    """Insert or return existing paper matched by DOI (or PMCID if no DOI)."""
    doi = paper_data.get("doi")
    pmcid = paper_data.get("pmcid")

    existing = None
    if doi:
        existing = session.query(Paper).filter_by(doi=doi).first()
    if not existing and pmcid:
        existing = session.query(Paper).filter_by(pmcid=pmcid).first()

    if existing:
        return existing

    authors = paper_data.get("authors", [])
    paper = Paper(
        pmid=paper_data.get("pmid"),
        pmcid=pmcid,
        doi=doi,
        title=paper_data.get("title"),
        journal=paper_data.get("journal"),
        authors_json=json.dumps(authors),
        year=paper_data.get("year"),
        citation_formatted=paper_data.get("citation_formatted"),
        source_db=paper_data.get("source_db", "pmc"),
    )
    session.add(paper)
    session.flush()
    logger.info("Inserted paper: %s", paper.doi or paper.pmcid)
    return paper


# ── Images ────────────────────────────────────────────────────────────────────

def upsert_image(session: Session, paper: Paper, image_data: dict) -> Optional[Image]:
    """Insert image if (paper_id, figure_label) not already present."""
    figure_label = image_data.get("figure_label", "")
    existing = (
        session.query(Image)
        .filter_by(paper_id=paper.id, figure_label=figure_label)
        .first()
    )
    if existing:
        return existing

    img = Image(
        paper_id=paper.id,
        file_path=image_data.get("file_path"),
        figure_label=figure_label,
        caption=image_data.get("caption"),
        source_url=image_data.get("source_url"),
        is_supplementary=image_data.get("is_supplementary", False),
        width_px=image_data.get("width_px"),
        height_px=image_data.get("height_px"),
        format=image_data.get("format"),
        raw_filename=image_data.get("raw_filename"),
    )
    session.add(img)
    session.flush()
    return img


# ── Macrophage Metadata ───────────────────────────────────────────────────────

def insert_metadata(session: Session, image: Image, meta: dict) -> MacrophageMetadata:
    """Insert or replace metadata for an image (one-to-one)."""
    existing = session.query(MacrophageMetadata).filter_by(image_id=image.id).first()
    if existing:
        session.delete(existing)
        session.flush()

    treatment = meta.get("treatment", [])
    stains = meta.get("stain_targets", [])

    entry = MacrophageMetadata(
        image_id=image.id,
        is_macrophage_image=meta.get("is_macrophage_image"),
        microscopy_type=meta.get("microscopy_type"),
        donor_species=meta.get("donor_species"),
        tissue_source=meta.get("tissue_source"),
        is_wildtype=meta.get("is_wildtype"),
        transgene=meta.get("transgene"),
        macrophage_phenotype=meta.get("macrophage_phenotype"),
        treatment_json=json.dumps(treatment) if isinstance(treatment, list) else treatment,
        treatment_dose=meta.get("treatment_dose"),
        incubation_time=meta.get("incubation_time"),
        stain_targets_json=json.dumps(stains) if isinstance(stains, list) else stains,
        donor_age=meta.get("donor_age"),
        confidence_score=meta.get("confidence"),
        extraction_model=meta.get("extraction_model"),
    )
    session.add(entry)
    session.flush()
    return entry


# ── Queries ───────────────────────────────────────────────────────────────────

def count_macrophage_images(session: Session) -> int:
    return (
        session.query(MacrophageMetadata)
        .filter(MacrophageMetadata.is_macrophage_image == True)
        .count()
    )


def images_needing_metadata(session: Session):
    """Return Image rows that have no MacrophageMetadata entry yet."""
    return (
        session.query(Image)
        .outerjoin(MacrophageMetadata)
        .filter(MacrophageMetadata.id == None)
        .all()
    )
