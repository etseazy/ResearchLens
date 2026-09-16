"""
Evidence selection via Maximal Marginal Relevance (MMR).

Reranking alone gives a relevance-ordered candidate list, but the top N by
relevance often means "five near-paraphrases of the same sentence" rather than
complementary coverage of a topic — exactly the failure mode the project's
original design brief called out ("you want complementary evidence rather than
five nearly identical paragraphs"). MMR balances relevance against redundancy
with what's already been selected:

    MMR(d) = lambda * relevance(d) - (1 - lambda) * max_sim(d, selected)

Redundancy is measured with token-set Jaccard similarity — simple and
dependency-free, and sufficient to catch the case that actually matters here:
near-duplicate or heavily overlapping passages.
"""

from __future__ import annotations

from dataclasses import dataclass


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


@dataclass
class EvidenceItem:
    chunk_id: str
    text: str
    relevance: float
    paper_id: str
    section: str
    paper_title: str
    page: int
    subsection: str | None = None


class EvidenceSelector:
    def __init__(self, lam: float = 0.7):
        self.lam = lam  # higher = favor relevance more; lower = favor diversity more

    def select(
        self, scored_candidates: list[tuple[EvidenceItem, float]], k: int = 5
    ) -> list[EvidenceItem]:
        pool = list(scored_candidates)
        token_cache = {item.chunk_id: set(item.text.lower().split()) for item, _ in pool}
        selected: list[EvidenceItem] = []

        while pool and len(selected) < k:
            best, best_score = None, float("-inf")
            for item, rel in pool:
                if not selected:
                    max_sim = 0.0
                else:
                    max_sim = max(
                        _jaccard(token_cache[item.chunk_id], token_cache[s.chunk_id])
                        for s in selected
                    )
                mmr = self.lam * rel - (1 - self.lam) * max_sim
                if mmr > best_score:
                    best_score, best = mmr, (item, rel)
            selected.append(best[0])
            pool.remove(best)
        return selected
