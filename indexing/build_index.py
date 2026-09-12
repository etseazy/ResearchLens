"""
IndexBuilder — the Phase 1 -> Phase 2 integration point.

This module is the *only* place that knows Phase 1's output format. It reads
Paper JSON records from disk (whatever `ingestion.pipeline.IngestionPipeline`
produced) and populates all three Phase 2 stores from them. It does not import
anything from the `ingestion` package — the contract between phases is the JSON
schema on disk, not shared code. That's deliberate: Phase 1 could be rewritten
entirely (different parser, different chunker) and Phase 2 wouldn't need to
change as long as the JSON shape stays the same.
"""

from __future__ import annotations

import glob
import json
import os

from .embeddings import SentenceTransformerEmbedder
from .lexical_store import BM25Index
from .vector_store import VectorStore

from storage.metadata_store import MetadataStore

DEFAULT_PAPERS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "ingestion", "output", "papers",
)
DEFAULT_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")


class IndexBuilder:
    def __init__(self, papers_dir: str | None = None, output_dir: str | None = None):
        self.papers_dir = papers_dir or DEFAULT_PAPERS_DIR
        self.output_dir = output_dir or DEFAULT_OUTPUT_DIR

    def _load_paper_records(self) -> list[dict]:
        paths = sorted(glob.glob(os.path.join(self.papers_dir, "*.json")))
        if not paths:
            raise FileNotFoundError(
                f"No paper records found in {self.papers_dir} — run Phase 1 "
                f"(run_phase1.py) first."
            )
        records = []
        for p in paths:
            with open(p, encoding="utf-8") as f:
                records.append(json.load(f))
        return records

    def build(self) -> dict:
        os.makedirs(self.output_dir, exist_ok=True)
        papers = self._load_paper_records()

        # 1. metadata store — structured facts about every paper/section/chunk/table
        db_path = os.path.join(self.output_dir, "metadata.db")
        if os.path.exists(db_path):
            os.remove(db_path)  # rebuild clean each time in phase 2
        store = MetadataStore(db_path)
        for paper in papers:
            store.upsert_paper(paper)

        all_chunks = store.get_all_chunks()
        chunk_ids = [c.chunk_id for c in all_chunks]
        chunk_texts = [c.text for c in all_chunks]

        if not chunk_ids:
            raise ValueError("No chunks found across ingested papers — nothing to index.")

        # 2. vector store — dense/semantic retrieval
        embedder = SentenceTransformerEmbedder()
        embedder.fit(chunk_texts)
        vectors = embedder.embed(chunk_texts)
        vector_store = VectorStore()
        vector_store.build(chunk_ids, vectors)
        vector_store.save(os.path.join(self.output_dir, "vector_store"))
        embedder.save(os.path.join(self.output_dir, "embedder.pkl"))

        # 3. lexical store — exact-term retrieval
        bm25 = BM25Index()
        bm25.build(chunk_ids, chunk_texts)
        bm25.save(os.path.join(self.output_dir, "bm25_index.pkl"))

        store.close()

        return {
            "papers_indexed": len(papers),
            "chunks_indexed": len(chunk_ids),
            "embedding_dim": embedder.dim,
            "output_dir": self.output_dir,
        }
