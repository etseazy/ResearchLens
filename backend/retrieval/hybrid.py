"""Hybrid retrieval: semantic (FAISS) + lexical (BM25), fused with Reciprocal Rank Fusion."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Sequence

from config import Settings
from retrieval.bm25 import BM25Index
from retrieval.embeddings import Embedder
from retrieval.vector_store import VectorStore


def reciprocal_rank_fusion(rankings: Sequence[Sequence[int]], k: int = 60) -> list[tuple[int, float]]:
    """Fuse several ranked lists of ids.

    Each list contributes 1 / (k + rank) to an item's score, where rank starts at 1.
    Items ranked well by *both* retrievers rise to the top; only ranks are used, so
    the incomparable raw scores (cosine vs BM25) never need to be normalised.
    Returns (id, fused_score) sorted best first.
    """
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


@dataclass
class Candidate:
    row: int
    rrf_score: float
    semantic_rank: int | None
    bm25_rank: int | None


@dataclass
class RetrievalResult:
    candidates: list[Candidate]
    semantic_hits: int
    bm25_hits: int


class HybridRetriever:
    def __init__(self, settings: Settings, embedder: Embedder, vectors: VectorStore, bm25: BM25Index):
        self.settings = settings
        self.embedder = embedder
        self.vectors = vectors
        self.bm25 = bm25

    def retrieve(self, query: str, allowed_rows: list[int]) -> RetrievalResult:
        semantic = self.vectors.search(
            self.embedder.encode_query(query), self.settings.semantic_top_k, allowed_rows
        )
        lexical = self.bm25.search(query, self.settings.bm25_top_k, allowed_rows)

        semantic_rank = {row: i for i, (row, _) in enumerate(semantic, start=1)}
        bm25_rank = {row: i for i, (row, _) in enumerate(lexical, start=1)}
        fused = reciprocal_rank_fusion(
            [[r for r, _ in semantic], [r for r, _ in lexical]], k=self.settings.rrf_k
        )
        candidates = [
            Candidate(row=row, rrf_score=score, semantic_rank=semantic_rank.get(row), bm25_rank=bm25_rank.get(row))
            for row, score in fused
        ]
        return RetrievalResult(candidates=candidates, semantic_hits=len(semantic), bm25_hits=len(lexical))
