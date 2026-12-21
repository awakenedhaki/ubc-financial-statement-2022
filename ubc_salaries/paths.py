"""Locations of every input and output of the pipeline.

All paths are absolute, derived from this file's location, so the pipeline can
be run from any working directory.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = ROOT / "config.toml"
FIGURES = ROOT / "figures"

DATA = ROOT / "data"
RAW = DATA / "raw"  # source documents, never modified
INTERIM = DATA / "interim"  # intermediate outputs, safe to regenerate
PROCESSED = DATA / "processed"  # analysis-ready tables
MANUAL = DATA / "manual"  # hand-curated inputs, tracked in git
REFERENCE = DATA / "reference"  # static lookup tables, tracked in git

# Remunerations
REMUNERATIONS_PDF = RAW / "remunerations.pdf"
RAW_REMUNERATIONS = INTERIM / "raw_remunerations.csv"
REMUNERATIONS = PROCESSED / "all_remunerations.csv"

# Professor directory
DIRECTORY_HTML = RAW / "raw_professor_directory.html"
DIRECTORY = PROCESSED / "professor_directory.csv"

# Name linkage
NICKNAMES = REFERENCE / "nicknames.csv"
LINK_DECISIONS = MANUAL / "link_decisions.csv"
LINK_CANDIDATES = INTERIM / "link_candidates.csv"
REVIEW_QUEUE = INTERIM / "review_queue.csv"
PROFESSOR_REMUNERATIONS = PROCESSED / "professor_remunerations.csv"
