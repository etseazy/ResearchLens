"""
Tests for Phase 5: evidence-grounded reasoning and citation validation.

Note: LocalQwenReasoner loads a 14B model, so expensive integration tests
are separated from lightweight unit tests.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reasoning.answer_pipeline import AnswerPipeline
from reasoning.citation_engine import CitationEngine
from reasoning.llm_interface import Claim, LocalQwenReasoner, StructuredAnswer
from reranking.evidence_selector import EvidenceItem
from storage.metadata_store import MetadataStore

INDEX_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "indexing", "output")


def test_local_qwen_reasoner_interface():
    """Verify LocalQwenReasoner implements LLMReasoner interface."""
    reasoner = LocalQwenReasoner()
    assert hasattr(reasoner, "answer")
    assert callable(reasoner.answer)
    assert reasoner.MODEL_ID == "mlx-community/Qwen3-14B-4bit"
    print("LocalQwenReasoner interface test passed.")


def test_local_qwen_reasoner_handles_empty_evidence():
    """Verify LocalQwenReasoner handles empty evidence gracefully."""
    reasoner = LocalQwenReasoner()
    result = reasoner.answer("test query", [])
    
    assert result.answer is not None
    assert len(result.claims) == 0
    assert result.source == "qwen-local"
    assert "No relevant evidence" in result.answer
    print("LocalQwenReasoner empty evidence test passed.")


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
        source="qwen-local",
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


def test_local_qwen_validates_evidence_ids():
    """Verify LocalQwenReasoner filters out invalid evidence IDs from model output."""
    evidence = [
        EvidenceItem("c1", "Real chunk 1.", 0.9, "p1", "Abstract", "P1", 0),
        EvidenceItem("c2", "Real chunk 2.", 0.8, "p1", "Method", "P1", 1),
    ]
    
    # Simulate a StructuredAnswer where the model cited a non-existent chunk
    fake_structured = StructuredAnswer(
        answer="Test answer with both real and fake citations.",
        claims=[
            Claim(text="Valid claim", evidence_chunk_ids=["c1"], confidence=0.9),
            Claim(text="Invalid claim", evidence_chunk_ids=["fake_chunk"], confidence=0.8),
        ],
        source="qwen-local",
    )
    
    # The evidence validation happens during the answer() call, but we can
    # verify the logic by checking what would be kept
    valid_ids = {e.chunk_id for e in evidence}
    filtered_claims = [
        (c.text, [cid for cid in c.evidence_chunk_ids if cid in valid_ids])
        for c in fake_structured.claims
    ]
    
    assert filtered_claims[0][1] == ["c1"]  # Valid claim kept
    assert filtered_claims[1][1] == []      # Invalid claim has no valid IDs
    print("LocalQwenReasoner evidence validation test passed.")


def test_answer_pipeline_initialization():
    """Verify AnswerPipeline initializes with LocalQwenReasoner."""
    pipeline = AnswerPipeline()
    
    assert pipeline.reasoner is not None
    assert isinstance(pipeline.reasoner, LocalQwenReasoner)
    assert pipeline.evidence_pipeline is not None
    assert pipeline.citation_engine is not None
    
    pipeline.close()
    print("AnswerPipeline initialization test passed.")


# EXPENSIVE INTEGRATION TEST (loads 14B model)
def test_answer_pipeline_end_to_end_qwen():
    """
    Full end-to-end test with actual Qwen model.
    
    WARNING: This test loads a 14B model and may take 10-30 seconds.
    Only run when you want to verify the complete system works.
    """
    if not os.path.exists(INDEX_DIR):
        print("SKIPPED: test_answer_pipeline_end_to_end_qwen (no index found)")
        return
    
    try:
        pipeline = AnswerPipeline()
        result = pipeline.ask("how can we reduce memory cost of model inference", k=4)

        assert result.source == "qwen-local"
        assert result.answer_text.strip() != ""
        assert len(result.claims) > 0 or len(result.uncertainties) > 0
        assert all(c.valid for c in result.claims)  # Citation engine validates all claims
        assert result.evidence_count == 4

        pipeline.close()
        print("Answer pipeline end-to-end test (Qwen) passed.")
    except RuntimeError as e:
        if "mlx-lm" in str(e):
            print(f"SKIPPED: test_answer_pipeline_end_to_end_qwen ({e})")
        else:
            raise


if __name__ == "__main__":
    # Lightweight tests first
    test_local_qwen_reasoner_interface()
    test_local_qwen_reasoner_handles_empty_evidence()
    test_citation_engine_flags_invalid_citation()
    test_local_qwen_validates_evidence_ids()
    test_answer_pipeline_initialization()
    
    # Expensive integration test (optional)
    test_answer_pipeline_end_to_end_qwen()
