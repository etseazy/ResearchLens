"""
End-to-end + unit tests for Phase 3.

Two layers, deliberately kept separate:
  1. `test_rrf_math` — a fully synthetic, hand-checkable test of the fusion
     formula itself, independent of any retrieval index. If this passes, the
     fusion math is correct regardless of what dense/lexical retrieval produce.
  2. `test_hybrid_retriever` — end-to-end through the real index built from the
     two sample papers, confirming fusion surfaces the right paper for both a
     dense-favoring (paraphrase) query and a lexical-favoring (exact-term) query,
     and that source_ranks correctly reports where each result came from.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from retrieval.fusion import reciprocal_rank_fusion
from retrieval.hybrid_retriever import HybridRetriever
from ingestion.pipeline import IngestionPipeline
from indexing.build_index import IndexBuilder

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_DIR = os.path.join(BASE, "sample_data")


def test_rrf_math():
    # doc A: #1 in both rankings -> should win outright
    # doc B: #2 in dense, absent from lexical
    # doc C: absent from dense, #1 in lexical
    rankings = {
        "dense": ["A", "B", "X"],
        "lexical": ["A", "C", "Y"],
    }
    fused = reciprocal_rank_fusion(rankings, k=60)
    fused_ids = [f.doc_id for f in fused]

    assert fused_ids[0] == "A"  # appears first in both -> highest combined score
    a = next(f for f in fused if f.doc_id == "A")
    assert a.source_ranks == {"dense": 1, "lexical": 1}

    # a doc appearing in only one list should score lower than one appearing,
    # even weakly, in both
    b = next(f for f in fused if f.doc_id == "B")
    assert b.source_ranks == {"dense": 2}
    assert b.fused_score < a.fused_score

    # manual arithmetic check
    expected_a = 1 / (60 + 1) + 1 / (60 + 1)
    assert abs(a.fused_score - expected_a) < 1e-9

    print("RRF math test passed.")


def _ensure_index_built():
    pipeline = IngestionPipeline()
    for fname in ("sample_paper.pdf", "sample_paper2.pdf"):
        pipeline.run_and_save(os.path.join(SAMPLE_DIR, fname))
    IndexBuilder().build()


def test_hybrid_retriever():
    _ensure_index_built()
    retriever = HybridRetriever()

    # dense-favoring: paraphrase, no shared exact vocabulary with the source text
    results = retriever.retrieve(
        "shrinking a large neural network down for cheaper deployment", top_k=3
    )
    assert results, "expected at least one fused result"
    assert results[0].chunk.paper_title == "A Study of Knowledge Distillation for Small Models"

    # lexical-favoring: exact technical terms
    results = retriever.retrieve("sparse attention block size global tokens", top_k=3)
    assert results[0].chunk.paper_title == "Sparse Attention for Efficient Transformer Inference"

    # every fused result must have appeared in at least one source ranking
    for r in results:
        assert r.dense_rank is not None or r.lexical_rank is not None

    retriever.close()
    print("Hybrid retriever end-to-end test passed.")


if __name__ == "__main__":
    test_rrf_math()
    test_hybrid_retriever()
