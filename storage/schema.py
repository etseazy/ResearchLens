"""
SQLite schema for the structured metadata store.

SQLite stands in for PostgreSQL here (zero external dependency, genuinely
production-viable at small/medium collection sizes). The schema is written to be a
direct, mechanical port to Postgres later: swap `storage/metadata_store.py`'s
connection layer for psycopg2/SQLAlchemy and these table definitions carry over
almost unchanged.
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    paper_id    TEXT PRIMARY KEY,
    source_file TEXT NOT NULL,
    title       TEXT NOT NULL,
    authors     TEXT NOT NULL,   -- JSON list
    num_pages   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sections (
    section_id   TEXT PRIMARY KEY,
    paper_id     TEXT NOT NULL REFERENCES papers(paper_id),
    name         TEXT NOT NULL,       -- normalized, e.g. "Method"
    raw_heading  TEXT,
    start_page   INTEGER NOT NULL,
    end_page     INTEGER NOT NULL,
    section_order INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id    TEXT PRIMARY KEY,
    paper_id    TEXT NOT NULL REFERENCES papers(paper_id),
    section     TEXT NOT NULL,
    subsection  TEXT,
    page        INTEGER NOT NULL,
    chunk_order INTEGER NOT NULL,
    chunk_type  TEXT NOT NULL,
    text        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tables_ (
    table_id  TEXT PRIMARY KEY,
    paper_id  TEXT NOT NULL REFERENCES papers(paper_id),
    page      INTEGER NOT NULL,
    caption   TEXT,
    headers   TEXT NOT NULL,   -- JSON list
    rows      TEXT NOT NULL    -- JSON list of lists
);

CREATE INDEX IF NOT EXISTS idx_chunks_paper ON chunks(paper_id);
CREATE INDEX IF NOT EXISTS idx_chunks_section ON chunks(section);
CREATE INDEX IF NOT EXISTS idx_sections_paper ON sections(paper_id);
CREATE INDEX IF NOT EXISTS idx_tables_paper ON tables_(paper_id);
"""
