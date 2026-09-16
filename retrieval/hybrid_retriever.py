"""
HybridRetriever — the Phase 2 -> Phase 3 integration point.

This is the only module that knows how to load Phase 2's output directory
(metadata.db, vector_store/, bm25_index.pkl, embedder.pkl). It calls
`vector_store.search()` and `bm25.search()` exactly as Phase 2's own CLI did —
nothing about embedding or indexing internals leaks in here — and its only new
contribution is fusing the two ranked lists it gets back.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from indexing.embeddings import SentenceTransformerEmbedder
from indexing.lexical_store import BM25Index
from indexing.vector_store import VectorStore
from storage.metadata_store import ChunkRecord, MetadataStore

from .fusion import FusedResult, reciprocal_rank_fusion

DEFAULT_INDEX_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "indexing", "output"
)


@dataclass
class RetrievalResult:
    chunk: ChunkRecord
    fused_score: float
    dense_rank: int | None       # None if it didn't appear in the dense candidate pool
    lexical_rank: int | None     # None if it didn't appear in the lexical candidate pool


class HybridRetriever:
    def __init__(self, index_dir: str | None = None):
        self.index_dir = index_dir or DEFAULT_INDEX_DIR
        db_path = os.path.join(self.index_dir, "metadata.db")
        if not os.path.exists(db_path):
            raise FileNotFoundError(
                f"No index found at {self.index_dir} — run `python run_phase2.py build` first."
            )
        self.store = MetadataStore(db_path)
        self.embedder = SentenceTransformerEmbedder.load(os.path.join(self.index_dir, "embedder.pkl"))
        self.vector_store = VectorStore.load(os.path.join(self.index_dir, "vector_store"))
        self.bm25 = BM25Index.load(os.path.join(self.index_dir, "bm25_index.pkl"))

    def close(self):
        self.store.close()

    def retrieve(
        self, query: str, top_k: int = 5, candidate_k: int = 20, rrf_k: int = 60
    ) -> list[RetrievalResult]:
        """
        Pulls `candidate_k` candidates from each retrieval mode (a wider pool than
        the final answer needs, so fusion has real signal to work with — mirrors
        the "dense -> 20 candidates, BM25 -> 20 candidates -> fuse" pattern), fuses
        them via RRF, and returns the top_k fused results resolved to full chunks.
        """
        query_vec = self.embedder.embed_query(query)
        dense_results = self.vector_store.search(query_vec, top_k=candidate_k)
        lexical_results = self.bm25.search(query, top_k=candidate_k)

        rankings = {
            "dense": [chunk_id for chunk_id, _ in dense_results],
            "lexical": [chunk_id for chunk_id, _ in lexical_results],
        }
        fused = reciprocal_rank_fusion(rankings, k=rrf_k)

        results = []
        for f in fused[:top_k]:
            chunk = self.store.get_chunk(f.doc_id)
            if chunk is None:
                continue
            results.append(
                RetrievalResult(
                    chunk=chunk,
                    fused_score=f.fused_score,
                    dense_rank=f.source_ranks.get("dense"),
                    lexical_rank=f.source_ranks.get("lexical"),
                )
            )
        return results
