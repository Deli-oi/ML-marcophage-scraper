"""
database/schema.py — SQLAlchemy ORM models.

Three tables:
  papers             — one row per academic article
  images             — one row per extracted figure (links to a paper)
  macrophage_metadata — LLM-extracted experimental details (links to an image)
"""

from datetime import datetime
from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey,
    Integer, String, Text, UniqueConstraint, create_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker

from config import DB_PATH


class Base(DeclarativeBase):
    pass


class Paper(Base):
    __tablename__ = "papers"

    id = Column(Integer, primary_key=True)
    pmid = Column(String(20))
    pmcid = Column(String(20), index=True)
    doi = Column(String(255), unique=True, nullable=True)
    title = Column(Text)
    journal = Column(String(512))
    authors_json = Column(Text)          # JSON list of author strings
    year = Column(Integer)
    citation_formatted = Column(Text)    # e.g. "Smith et al. (2023) Nature …"
    source_db = Column(String(50))       # "pmc", "europepmc", "springer", "elsevier"
    scraped_at = Column(DateTime, default=datetime.utcnow)

    images = relationship("Image", back_populates="paper", cascade="all, delete-orphan")


class Image(Base):
    __tablename__ = "images"
    __table_args__ = (
        UniqueConstraint("paper_id", "figure_label", name="uq_paper_figure"),
    )

    id = Column(Integer, primary_key=True)
    paper_id = Column(Integer, ForeignKey("papers.id"), nullable=False, index=True)
    file_path = Column(Text)             # relative path under data/images/
    figure_label = Column(String(64))    # e.g. "Fig. 1A", "Supplementary Fig. S3"
    caption = Column(Text)
    source_url = Column(Text)
    is_supplementary = Column(Boolean, default=False)
    width_px = Column(Integer)
    height_px = Column(Integer)
    format = Column(String(10))          # "png", "jpg", "tiff", "gif"
    raw_filename = Column(String(512))
    downloaded_at = Column(DateTime, default=datetime.utcnow)

    paper = relationship("Paper", back_populates="images")
    metadata_entry = relationship(
        "MacrophageMetadata", back_populates="image",
        uselist=False, cascade="all, delete-orphan",
    )


class MacrophageMetadata(Base):
    __tablename__ = "macrophage_metadata"

    id = Column(Integer, primary_key=True)
    image_id = Column(Integer, ForeignKey("images.id"), nullable=False, unique=True)

    # LLM-extracted fields
    is_macrophage_image = Column(Boolean)
    microscopy_type = Column(String(64))   # fluorescence | confocal | bright-field | …
    donor_species = Column(String(64))     # mouse | human | rat | IPSC | other
    tissue_source = Column(String(128))    # bone-marrow | liver | alveolar | …
    is_wildtype = Column(Boolean)
    transgene = Column(String(256))
    macrophage_phenotype = Column(String(32))  # M0 | M1 | M2 | M2a | M2b | M2c | unknown
    treatment_json = Column(Text)          # JSON list of treatment strings
    treatment_dose = Column(String(256))
    incubation_time = Column(String(128))
    stain_targets_json = Column(Text)      # JSON list of stain targets
    donor_age = Column(String(128))
    confidence_score = Column(Float)
    extraction_model = Column(String(64))  # which Claude model was used

    image = relationship("Image", back_populates="metadata_entry")


# ── Engine / Session factory ──────────────────────────────────────────────────

def get_engine(db_path=None):
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite:///{path}", echo=False)


def init_db(db_path=None):
    """Create all tables (idempotent)."""
    engine = get_engine(db_path)
    Base.metadata.create_all(engine)
    return engine


SessionLocal = sessionmaker(bind=get_engine())
