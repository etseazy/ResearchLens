"""
MetadataStore — the structured half of the knowledge store.

Everything that is *facts about the collection* (which papers exist, what sections
and chunks they contain, what's in their tables) lives here. This is deliberately
separate from the vector store and lexical index: retrieval finds candidate
chunk_ids, and this store is where you go to resolve a chunk_id back into full
context (paper title, section, page, surrounding chunks) for citation and display.

Swappable for Postgres later: replace the sqlite3 connection with psycopg2/
SQLAlchemy and keep the same method signatures — nothing above this layer should
need to change.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Optional

from .schema import SCHEMA


@dataclass
class ChunkRecord:
    chunk_id: str
    paper_id: str
    section: str
    subsection: Optional[str]
    page: int
    chunk_order: int
    chunk_type: str
    text: str
    # denormalized for convenience when a chunk is returned standalone (e.g. from
    # a retrieval result) so callers don't need a second lookup just to cite it
    paper_title: Optional[str] = None


class MetadataStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    # ---- writes -------------------------------------------------------------

    def upsert_paper(self, paper: dict):
        cur = self.conn.cursor()
        cur.execute(
            """INSERT OR REPLACE INTO papers (paper_id, source_file, title, authors, num_pages)
               VALUES (?, ?, ?, ?, ?)""",
            (
                paper["paper_id"],
                paper["source_file"],
                paper["title"],
                json.dumps(paper["authors"]),
                paper["num_pages"],
            ),
        )

        for s_order, section in enumerate(paper["sections"]):
            section_id = f"{paper['paper_id']}_s{s_order}"
            cur.execute(
                """INSERT OR REPLACE INTO sections
                   (section_id, paper_id, name, raw_heading, start_page, end_page, section_order)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    section_id,
                    paper["paper_id"],
                    section["name"],
                    section.get("raw_heading"),
                    section["start_page"],
                    section["end_page"],
                    s_order,
                ),
            )
            for chunk in section["chunks"]:
                cur.execute(
                    """INSERT OR REPLACE INTO chunks
                       (chunk_id, paper_id, section, subsection, page, chunk_order, chunk_type, text)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        chunk["chunk_id"],
                        paper["paper_id"],
                        chunk["section"],
                        chunk.get("subsection"),
                        chunk["page"],
                        chunk["order"],
                        chunk["chunk_type"],
                        chunk["text"],
                    ),
                )

        for table in paper.get("tables", []):
            cur.execute(
                """INSERT OR REPLACE INTO tables_
                   (table_id, paper_id, page, caption, headers, rows)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    table["table_id"],
                    paper["paper_id"],
                    table["page"],
                    table.get("caption"),
                    json.dumps(table["headers"]),
                    json.dumps(table["rows"]),
                ),
            )
        self.conn.commit()

    # ---- reads ----------------------------------------------------------------

    def list_papers(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM papers").fetchall()
        return [self._paper_row_to_dict(r) for r in rows]

    def get_paper(self, paper_id: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM papers WHERE paper_id = ?", (paper_id,)
        ).fetchone()
        return self._paper_row_to_dict(row) if row else None

    def get_chunk(self, chunk_id: str) -> Optional[ChunkRecord]:
        row = self.conn.execute(
            """SELECT c.*, p.title as paper_title FROM chunks c
               JOIN papers p ON p.paper_id = c.paper_id
               WHERE c.chunk_id = ?""",
            (chunk_id,),
        ).fetchone()
        return self._chunk_row_to_record(row) if row else None

    def get_chunks(
        self, paper_id: Optional[str] = None, section: Optional[str] = None
    ) -> list[ChunkRecord]:
        query = """SELECT c.*, p.title as paper_title FROM chunks c
                   JOIN papers p ON p.paper_id = c.paper_id WHERE 1=1"""
        params: list = []
        if paper_id:
            query += " AND c.paper_id = ?"
            params.append(paper_id)
        if section:
            query += " AND c.section = ?"
            params.append(section)
        query += " ORDER BY c.paper_id, c.chunk_order"
        rows = self.conn.execute(query, params).fetchall()
        return [self._chunk_row_to_record(r) for r in rows]

    def get_all_chunks(self) -> list[ChunkRecord]:
        return self.get_chunks()

    def get_tables(self, paper_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM tables_ WHERE paper_id = ?", (paper_id,)
        ).fetchall()
        out = []
        for r in rows:
            out.append(
                {
                    "table_id": r["table_id"],
                    "paper_id": r["paper_id"],
                    "page": r["page"],
                    "caption": r["caption"],
                    "headers": json.loads(r["headers"]),
                    "rows": json.loads(r["rows"]),
                }
            )
        return out

    # ---- helpers --------------------------------------------------------------

    @staticmethod
    def _paper_row_to_dict(row: sqlite3.Row) -> dict:
        return {
            "paper_id": row["paper_id"],
            "source_file": row["source_file"],
            "title": row["title"],
            "authors": json.loads(row["authors"]),
            "num_pages": row["num_pages"],
        }

    @staticmethod
    def _chunk_row_to_record(row: sqlite3.Row) -> ChunkRecord:
        return ChunkRecord(
            chunk_id=row["chunk_id"],
            paper_id=row["paper_id"],
            section=row["section"],
            subsection=row["subsection"],
            page=row["page"],
            chunk_order=row["chunk_order"],
            chunk_type=row["chunk_type"],
            text=row["text"],
            paper_title=row["paper_title"] if "paper_title" in row.keys() else None,
        )
