"""
EvidencePipeline — the Phase 3 -> Phase 4 integration point.

Calls HybridRetriever.retrieve() exactly as Phase 3's own CLI did, reranks the
candidates with a cross-encoder-style scorer, and selects a small, non-redundant
evidence set via MMR. This is the object every later phase (5's reasoning, 6's
verification/comparison) calls to get evidence for a query — none of them touch
retrieval, fusion, or reranking internals directly.
"""

from __future__ import annotations

from retrieval.hybrid_retriever import HybridRetriever

from .evidence_selector import EvidenceItem, EvidenceSelector
from .reranker import LexicalOverlapReranker, Reranker


class EvidencePipeline:
    def __init__(
        self,
        index_dir: str | None = None,
        reranker: Reranker | None = None,
        mmr_lambda: float = 0.7,
    ):
        self.retriever = HybridRetriever(index_dir)
        # fit the reranker's IDF table on the whole corpus, same spirit as BM25 —
        # rarer shared terms should count for more when scoring (query, passage) pairs
        all_texts = [c.text for c in self.retriever.store.get_all_chunks()]
        self.reranker = reranker or LexicalOverlapReranker(corpus_texts=all_texts)
        self.selector = EvidenceSelector(lam=mmr_lambda)

    def close(self):
        self.retriever.close()

    def get_evidence(
        self, query: str, k: int = 5, candidate_pool: int = 20, rerank_pool: int = 15
    ) -> list[EvidenceItem]:
        retrieved = self.retriever.retrieve(query, top_k=rerank_pool, candidate_k=candidate_pool)
        reranked = self.reranker.rerank(query, retrieved)  # [(RetrievalResult, score), ...] desc

        scored_items = [
            (
                EvidenceItem(
                    chunk_id=r.chunk.chunk_id,
                    text=r.chunk.text,
                    relevance=score,
                    paper_id=r.chunk.paper_id,
                    section=r.chunk.section,
                    paper_title=r.chunk.paper_title or "",
                    page=r.chunk.page,
                    subsection=r.chunk.subsection,
                ),
                score,
            )
            for r, score in reranked
        ]
        return self.selector.select(scored_items, k=k)
