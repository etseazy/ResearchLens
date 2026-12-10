"""Filesystem + JSON persistence.

data/metadata/papers.json  - paper records
data/metadata/chunks.json  - every chunk (chunk_id, paper_id, page_number, text)
data/metadata/insights/    - cached Paper Insights per paper

Chunk row i in chunks.json is vector row i in FAISS and token row i in BM25.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Optional

from models import Chunk, Paper


def _atomic_write(path: Path, payload) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


class PaperStore:
    def __init__(self, metadata_dir: Path):
        self.lock = threading.RLock()
        self._papers_path = metadata_dir / "papers.json"
        self._chunks_path = metadata_dir / "chunks.json"
        self.insights_dir = metadata_dir / "insights"
        self.insights_dir.mkdir(parents=True, exist_ok=True)

        self._papers: dict[str, Paper] = {}
        self._chunks: list[Chunk] = []
        self._rows_by_paper: dict[str, list[int]] = {}

        if self._papers_path.exists():
            raw = json.loads(self._papers_path.read_text(encoding="utf-8"))
            self._papers = {p["id"]: Paper(**p) for p in raw}
        if self._chunks_path.exists():
            raw = json.loads(self._chunks_path.read_text(encoding="utf-8"))
            self._chunks = [Chunk(**c) for c in raw]
        self._reindex_rows()

    def _reindex_rows(self) -> None:
        self._rows_by_paper = {}
        for row, chunk in enumerate(self._chunks):
            self._rows_by_paper.setdefault(chunk.paper_id, []).append(row)

    # ---- papers ----
    def list_papers(self) -> list[Paper]:
        with self.lock:
            return sorted(self._papers.values(), key=lambda p: p.added_at, reverse=True)

    def get(self, paper_id: str) -> Optional[Paper]:
        with self.lock:
            return self._papers.get(paper_id)

    def find_by_hash(self, file_hash: str) -> Optional[Paper]:
        with self.lock:
            return next((p for p in self._papers.values() if p.file_hash == file_hash), None)

    def save_paper(self, paper: Paper) -> Paper:
        with self.lock:
            self._papers[paper.id] = paper
            _atomic_write(self._papers_path, [p.model_dump() for p in self._papers.values()])
            return paper

    # ---- chunks ----
    @property
    def chunk_count(self) -> int:
        return len(self._chunks)

    def all_chunks(self) -> list[Chunk]:
        with self.lock:
            return list(self._chunks)

    def chunk_at(self, row: int) -> Chunk:
        return self._chunks[row]

    def rows_for_paper(self, paper_id: str) -> list[int]:
        with self.lock:
            return list(self._rows_by_paper.get(paper_id, []))

    def append_chunks(self, chunks: list[Chunk]) -> int:
        """Append chunks and persist. Returns the row of the first appended chunk."""
        with self.lock:
            first_row = len(self._chunks)
            self._chunks.extend(chunks)
            self._reindex_rows()
            _atomic_write(self._chunks_path, [c.model_dump() for c in self._chunks])
            return first_row

    def truncate_chunks(self, length: int) -> None:
        """Roll back to `length` chunks (used if index update fails after an append)."""
        with self.lock:
            self._chunks = self._chunks[:length]
            self._reindex_rows()
            _atomic_write(self._chunks_path, [c.model_dump() for c in self._chunks])

    # ---- insights cache ----
    def load_insights(self, paper_id: str) -> Optional[dict]:
        path = self.insights_dir / f"{paper_id}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def save_insights(self, paper_id: str, payload: dict) -> None:
        _atomic_write(self.insights_dir / f"{paper_id}.json", payload)
