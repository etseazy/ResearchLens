"""
Reciprocal Rank Fusion (RRF).

The core idea: instead of trying to make dense similarity scores and BM25 scores
comparable (they live on completely different, incompatible scales), only use each
ranking's *rank order*. A document gets:

    score(d) = sum over each ranking R that contains d of  1 / (k + rank_R(d))

where rank_R(d) is 1-indexed position of d in ranking R. Documents that rank well
in *either* list score well overall; documents that rank well in *both* score best
of all. `k` (60 by default, the standard value from the original RRF paper) damps
the influence of any single very-high rank so one list can't dominate the fusion.

This is deliberately generic — it takes any number of named rankings, not just
"dense" and "lexical" — so Phase 6's knowledge-graph retrieval can be folded in
later as a third ranking with zero changes here.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass


@dataclass
class FusedResult:
    doc_id: str
    fused_score: float
    # which source rankings this doc appeared in, and at what rank (1-indexed) —
    # kept for transparency/debugging, e.g. "this was #1 in dense, absent from BM25"
    source_ranks: dict[str, int]


def reciprocal_rank_fusion(
    rankings: dict[str, list[str]], k: int = 60
) -> list[FusedResult]:
    """
    rankings: {"dense": [doc_id, doc_id, ...], "lexical": [doc_id, ...], ...}
              each list already sorted best-first.
    Returns a list of FusedResult sorted by fused_score descending.
    """
    scores: dict[str, float] = defaultdict(float)
    source_ranks: dict[str, dict[str, int]] = defaultdict(dict)

    for source_name, doc_ids in rankings.items():
        for rank, doc_id in enumerate(doc_ids, start=1):
            scores[doc_id] += 1.0 / (k + rank)
            source_ranks[doc_id][source_name] = rank

    fused = [
        FusedResult(doc_id=doc_id, fused_score=score, source_ranks=source_ranks[doc_id])
        for doc_id, score in scores.items()
    ]
    fused.sort(key=lambda r: -r.fused_score)
    return fused
