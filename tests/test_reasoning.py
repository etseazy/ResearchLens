"""
Tests for Phase 5: evidence-grounded reasoning and citation validation.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reasoning.answer_pipeline import AnswerPipeline
from reasoning.citation_engine import CitationEngine
from reasoning.llm_interface import Claim, ExtractiveReasoner, StructuredAnswer
from reranking.evidence_selector import EvidenceItem
from storage.metadata_store import MetadataStore

INDEX_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "indexing", "output")


def test_extractive_reasoner_grounds_every_claim():
    evidence = [
        EvidenceItem("c1", "Sparse attention reduces the cost of inference significantly.", 0.9, "p1", "Abstract", "P1", 0),
        EvidenceItem("c2", "The model was evaluated on LongBench.", 0.7, "p1", "Experiments", "P1", 3),
    ]
    reasoner = ExtractiveReasoner()
    result = reasoner.answer("how is inference cost reduced", evidence)

    assert result.source == "extractive"
    assert len(result.claims) == 2
    for claim in result.claims:
        assert len(claim.evidence_chunk_ids) == 1
        assert claim.evidence_chunk_ids[0] in {"c1", "c2"}
        assert 0.0 <= claim.confidence <= 1.0
    print("Extractive reasoner grounding test passed.")


def test_citation_engine_flags_invalid_citation():
    """Simulates a reasoner citing a chunk that was never in the evidence set —
    the exact failure mode the citation engine exists to catch."""
    evidence = [
        EvidenceItem("real_chunk", "Real evidence text.", 0.9, "p1", "Method", "P1", 0),
    ]
    fake_answer = StructuredAnswer(
        answer="A claim with a hallucinated citation.",
        claims=[
            Claim(text="Grounded claim", evidence_chunk_ids=["real_chunk"], confidence=0.8),
            Claim(text="Hallucinated claim", evidence_chunk_ids=["chunk_never_shown"], confidence=0.9),
        ],
        source="test",
    )

    store = MetadataStore(os.path.join(INDEX_DIR, "metadata.db"))
    engine = CitationEngine(store)
    formatted = engine.process(fake_answer, evidence)

    assert formatted[0].valid is True
    assert len(formatted[0].citations) == 1
    assert formatted[1].valid is False
    assert len(formatted[1].citations) == 0  # unresolvable citation is dropped, not fabricated
    store.close()
    print("Citation engine invalid-citation test passed.")


def test_answer_pipeline_end_to_end():
    pipeline = AnswerPipeline()
    result = pipeline.ask("how can we reduce memory cost of model inference", k=4)

    assert result.source == "extractive"  # no ANTHROPIC_API_KEY in this environment
    assert result.answer_text.strip() != ""
    assert len(result.claims) > 0
    assert all(c.valid for c in result.claims)  # extractive reasoner only ever cites what it was shown
    assert result.evidence_count == 4

    pipeline.close()
    print("Answer pipeline end-to-end test passed.")


if __name__ == "__main__":
    test_extractive_reasoner_grounds_every_claim()
    test_citation_engine_flags_invalid_citation()
    test_answer_pipeline_end_to_end()
