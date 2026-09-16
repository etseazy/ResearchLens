"""
Core data models for the structure-aware paper representation.

These are the objects every later phase (indexing, retrieval, reasoning) builds on.
Nothing downstream should ever have to re-parse a PDF or guess at structure — if a
question needs "which section did this come from" or "what page is this on", the
answer must already live on the object.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, asdict
from typing import Optional


def make_id(*parts: str) -> str:
    """Deterministic short id from arbitrary string parts."""
    h = hashlib.sha1("::".join(parts).encode("utf-8")).hexdigest()
    return h[:12]


@dataclass
class Table:
    table_id: str
    paper_id: str
    page: int
    caption: Optional[str]
    headers: list[str]
    rows: list[list[str]]

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Chunk:
    """
    A structure-aware unit of text. This is the atomic thing that gets embedded,
    indexed, retrieved, and cited — every chunk always knows where it came from.
    """
    chunk_id: str
    paper_id: str
    section: str
    subsection: Optional[str]
    page: int
    order: int              # position within the section, for reconstructing context
    chunk_type: str         # "paragraph" | "heading" | "caption"
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Section:
    name: str                 # normalized section name, e.g. "Experiments"
    raw_heading: str          # heading text as it appeared in the PDF
    start_page: int
    end_page: int
    chunks: list[Chunk] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


@dataclass
class Paper:
    paper_id: str
    source_file: str
    title: str
    authors: list[str]
    num_pages: int
    sections: list[Section] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)

    def all_chunks(self) -> list[Chunk]:
        return [c for s in self.sections for c in s.chunks]

    def to_dict(self) -> dict:
        return {
            "paper_id": self.paper_id,
            "source_file": self.source_file,
            "title": self.title,
            "authors": self.authors,
            "num_pages": self.num_pages,
            "sections": [s.to_dict() for s in self.sections],
            "tables": [t.to_dict() for t in self.tables],
        }
