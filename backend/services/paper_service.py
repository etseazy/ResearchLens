"""Paper lifecycle: upload/import -> extraction -> chunking -> embeddings -> FAISS + BM25 -> indexed."""
from __future__ import annotations

import hashlib
import logging
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

from config import Settings
from errors import (
    BadRequestError,
    IndexingError,
    NotFoundError,
    PaperNotReadyError,
    ResearchLensError,
)
from ingestion.chunker import chunk_pages
from ingestion.pdf_parser import parse_pdf
from models import ImportUrlRequest, Paper, PaperUpdate
from retrieval.bm25 import BM25Index
from retrieval.embeddings import Embedder
from retrieval.vector_store import VectorStore
from storage.paper_store import PaperStore

log = logging.getLogger("researchlens.papers")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class PaperService:
    def __init__(self, settings: Settings, store: PaperStore, embedder: Embedder, vectors: VectorStore, bm25: BM25Index):
        self.settings = settings
        self.store = store
        self.embedder = embedder
        self.vectors = vectors
        self.bm25 = bm25
        self.index_error: str | None = None
        self._ingest_lock = threading.Lock()  # one indexing job at a time

        for paper in store.list_papers():  # jobs interrupted by a server restart
            if paper.status == "processing":
                paper.status, paper.error = "failed", "Indexing was interrupted by a server restart. Upload the file again."
                store.save_paper(paper)
        self._sync_indexes()

    # ---- index consistency ----
    def _sync_indexes(self) -> None:
        """FAISS rows, BM25 rows and chunks.json rows must line up; rebuild if they do not."""
        n = self.store.chunk_count
        if self.vectors.ntotal == n and self.bm25.size == n:
            return
        try:
            self._rebuild_indexes()
            self.index_error = None
        except ResearchLensError as exc:
            self.index_error = f"Search indexes are out of sync and could not be rebuilt: {exc}"
            log.error(self.index_error)

    def _rebuild_indexes(self) -> None:
        chunks = self.store.all_chunks()
        self.vectors.reset()
        self.bm25.reset()
        if chunks:
            texts = [c.text for c in chunks]
            self.vectors.add(self.embedder.encode(texts))
            self.bm25.add(texts)
        if chunks:
            self.vectors.save()
        self.bm25.save()

    def require_indexes_ready(self) -> None:
        if self.index_error:
            raise IndexingError(self.index_error)

    # ---- lookups ----
    def get(self, paper_id: str) -> Paper:
        paper = self.store.get(paper_id)
        if paper is None:
            raise NotFoundError(f"Paper '{paper_id}' was not found.")
        return paper

    def require_indexed(self, paper_id: str) -> Paper:
        paper = self.get(paper_id)
        if paper.status == "processing":
            raise PaperNotReadyError("This paper is still being indexed. Try again in a moment.")
        if paper.status == "failed":
            raise PaperNotReadyError(f"This paper failed to index: {paper.error}")
        return paper

    def pdf_path(self, paper_id: str) -> Path:
        self.get(paper_id)
        return self.settings.papers_dir / f"{paper_id}.pdf"

    def update(self, paper_id: str, patch: PaperUpdate) -> Paper:
        paper = self.get(paper_id)
        data = patch.model_dump(exclude_unset=True)
        for key, value in data.items():
            if isinstance(value, str):
                value = value.strip() or None
            if key == "title" and not value:
                continue
            if key == "authors":
                value = [a.strip() for a in (value or []) if a.strip()]
            setattr(paper, key, value)
        return self.store.save_paper(paper)

    # ---- creating papers ----
    def create_from_upload(self, filename: str, data: bytes) -> tuple[Paper, bool]:
        """Store the PDF and create a record. Returns (paper, should_start_indexing)."""
        if not data.startswith(b"%PDF"):
            raise BadRequestError("That file is not a PDF.")
        if len(data) > self.settings.max_upload_mb * 1024 * 1024:
            raise BadRequestError(f"PDF is larger than the {self.settings.max_upload_mb} MB limit (MAX_UPLOAD_MB).")
        file_hash = hashlib.sha256(data).hexdigest()
        existing = self.store.find_by_hash(file_hash)
        if existing and existing.status != "failed":
            return existing, False
        paper_id = existing.id if existing else uuid.uuid4().hex[:12]
        (self.settings.papers_dir / f"{paper_id}.pdf").write_bytes(data)
        paper = Paper(
            id=paper_id,
            title=Path(filename).stem or "Untitled",
            filename=filename,
            status="processing",
            file_hash=file_hash,
            added_at=existing.added_at if existing else _now(),
        )
        return self.store.save_paper(paper), True

    def create_from_url(self, req: ImportUrlRequest) -> Paper:
        if not re.match(r"^https?://", req.pdf_url):
            raise BadRequestError("pdf_url must be an http(s) link.")
        safe = re.sub(r"[^\w\- ]+", "", req.title)[:60].strip() or "paper"
        paper = Paper(
            id=uuid.uuid4().hex[:12],
            title=req.title,
            authors=req.authors,
            year=req.year,
            venue=req.venue,
            doi=req.doi,
            arxiv_id=req.arxiv_id,
            abstract=req.abstract,
            url=req.url,
            filename=f"{safe}.pdf",
            status="processing",
            source="semantic_scholar",
            added_at=_now(),
        )
        return self.store.save_paper(paper)

    def _download(self, url: str, dest: Path) -> str:
        limit = self.settings.max_upload_mb * 1024 * 1024
        data = bytearray()
        try:
            with httpx.stream(
                "GET", url, follow_redirects=True, timeout=60, headers={"User-Agent": "ResearchLens/1.0"}
            ) as r:
                if r.status_code != 200:
                    raise BadRequestError(f"Could not download the PDF (HTTP {r.status_code}). The publisher may block automated downloads; download it manually and use Import Papers.")
                for part in r.iter_bytes():
                    data.extend(part)
                    if len(data) > limit:
                        raise BadRequestError(f"PDF is larger than the {self.settings.max_upload_mb} MB limit.")
        except httpx.HTTPError as exc:
            raise BadRequestError(f"Could not download the PDF: {exc}") from exc
        if not bytes(data[:5]).startswith(b"%PDF"):
            raise BadRequestError("The link did not return a PDF file. Download it manually and use Import Papers.")
        dest.write_bytes(bytes(data))
        return hashlib.sha256(data).hexdigest()

    # ---- indexing ----
    def _fail(self, paper: Paper, message: str) -> None:
        log.error("Indexing %s failed: %s", paper.id, message)
        paper.status, paper.error = "failed", message
        self.store.save_paper(paper)

    def ingest(self, paper_id: str, pdf_url: str | None = None) -> None:
        """Runs in a background task. Never raises: failures are recorded on the paper."""
        paper = self.get(paper_id)
        pdf_path = self.settings.papers_dir / f"{paper_id}.pdf"
        with self._ingest_lock:
            try:
                if pdf_url:
                    paper.file_hash = self._download(pdf_url, pdf_path)
                    duplicate = self.store.find_by_hash(paper.file_hash)
                    if duplicate and duplicate.id != paper.id and duplicate.status == "indexed":
                        pdf_path.unlink(missing_ok=True)
                        raise BadRequestError(f"This paper is already in your library as \"{duplicate.title}\".")

                parsed = parse_pdf(pdf_path)
                if paper.source == "upload" and parsed.title:
                    paper.title = parsed.title
                if not paper.authors:
                    paper.authors = parsed.authors
                paper.year = paper.year or parsed.year
                paper.doi = paper.doi or parsed.doi
                paper.arxiv_id = paper.arxiv_id or parsed.arxiv_id
                paper.abstract = paper.abstract or parsed.abstract
                paper.pages = parsed.page_count

                chunks = chunk_pages(paper.id, parsed.pages, self.settings.chunk_tokens, self.settings.chunk_overlap_tokens)
                if not chunks:
                    raise IndexingError("No text chunks could be created from this PDF.")
                texts = [c.text for c in chunks]
                vectors = self.embedder.encode(texts)  # may raise ModelUnavailableError

                with self.store.lock:
                    self.require_indexes_ready()
                    first_row = self.store.append_chunks(chunks)
                    try:
                        self.vectors.add(vectors)
                        self.bm25.add(texts)
                        self.vectors.save()
                        self.bm25.save()
                    except Exception as exc:
                        self.store.truncate_chunks(first_row)
                        self._rebuild_indexes()
                        raise IndexingError(f"Updating the search indexes failed: {exc}") from exc

                paper.chunk_count = len(chunks)
                paper.status, paper.error = "indexed", None
                self.store.save_paper(paper)
            except ResearchLensError as exc:
                self._fail(paper, str(exc))
            except Exception as exc:  # unexpected: still surface it to the user
                self._fail(paper, f"Indexing failed: {exc}")
