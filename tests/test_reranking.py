"""
Tests for Phase 4: reranking and evidence selection.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reranking.evidence_pipeline import EvidencePipeline
from reranking.evidence_selector import EvidenceItem, EvidenceSelector
from reranking.reranker import CrossEncoderReranker


def test_reranker_scores_relevant_passage_higher():
    # Neural cross-encoder should score a passage about the query topic higher
    # than an unrelated passage
    reranker = CrossEncoderReranker()
    query = "sparse attention block size"
    
    relevant_passage = "We evaluate sparse attention block size choices in an ablation study."
    unrelated_passage = "This paper discusses transformers in a general and unrelated way."

    relevant_score = reranker.score(query, relevant_passage)
    unrelated_score = reranker.score(query, unrelated_passage)

    assert relevant_score > unrelated_score
    print(f"Reranker relevance test passed (relevant={relevant_score:.4f}, unrelated={unrelated_score:.4f}).")


def test_mmr_prefers_diversity_over_a_near_duplicate():
    # two near-identical high-relevance passages + one lower-relevance but
    # genuinely different passage
    a = EvidenceItem("a", "sparse attention reduces computational cost significantly", 0.9, "p1", "Method", "P1", 0)
    b = EvidenceItem("b", "sparse attention reduces computational cost quite a bit", 0.85, "p1", "Method", "P1", 0)
    c = EvidenceItem("c", "the model was trained on eight GPUs for three days", 0.4, "p1", "Experiments", "P1", 1)

    selector = EvidenceSelector(lam=0.5)  # weight diversity meaningfully
    selected = selector.select([(a, a.relevance), (b, b.relevance), (c, c.relevance)], k=2)
    selected_ids = {item.chunk_id for item in selected}

    assert "a" in selected_ids  # top relevance always included
    assert "b" not in selected_ids  # near-duplicate of "a" should be skipped in favor of...
    assert "c" in selected_ids  # ...the genuinely different passage
    print("MMR diversity test passed.")


def test_evidence_pipeline_end_to_end():
    pipeline = EvidencePipeline()
    evidence = pipeline.get_evidence("how can we reduce memory cost of model inference", k=5)

    assert len(evidence) > 0
    chunk_ids = [e.chunk_id for e in evidence]
    assert len(chunk_ids) == len(set(chunk_ids))  # no duplicate chunks in the evidence set

    # relevance scores should be sorted no-worse than a naive expectation: the
    # reranker's own scores, in the order MMR returned them, shouldn't be wildly
    # non-monotonic for the first couple of picks (diversity can reorder later ones)
    assert evidence[0].relevance >= evidence[-1].relevance

    pipeline.close()
    print("Evidence pipeline end-to-end test passed.")


if __name__ == "__main__":
    test_reranker_prefers_exact_phrase_match()
    test_mmr_prefers_diversity_over_a_near_duplicate()
    test_evidence_pipeline_end_to_end()
