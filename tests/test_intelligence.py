"""
Tests for Phase 6: knowledge graph, claim verification, comparison, gap analysis.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intelligence.comparison import PaperComparator
from intelligence.gap_analysis import ResearchGapAnalyzer
from intelligence.knowledge_graph import KnowledgeGraph
from intelligence.verification import ClaimVerifier
from reranking.evidence_selector import EvidenceItem
from storage.metadata_store import MetadataStore

INDEX_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "indexing", "output")


def test_knowledge_graph_build():
    store = MetadataStore(os.path.join(INDEX_DIR, "metadata.db"))
    kg = KnowledgeGraph.build(store)

    assert len(kg.paper_titles) == 2
    assert "sparse attention" in kg.entities()
    assert "knowledge distillation" in kg.entities()

    sparse_papers = kg.papers_for_entity("sparse attention")
    assert len(sparse_papers) == 1
    related = kg.related_entities("sparse attention")
    assert "self-attention" in related or "transformer" in related

    store.close()
    print("Knowledge graph test passed.")


def test_claim_verifier_heuristic_contradicted_path():
    """The sample corpus has no real negation examples, so this exercises the
    CONTRADICTED path directly with synthetic evidence rather than relying on
    (un-guaranteed) luck from the real corpus."""
    verifier = ClaimVerifier.__new__(ClaimVerifier)  # bypass __init__ (no retriever needed for this unit test)

    evidence = [
        EvidenceItem("e1", "The method does not improve accuracy over the baseline.", 0.8, "p1", "Results", "P1", 4),
    ]
    verdict = verifier._verify_heuristic("The method improves accuracy", evidence)
    assert verdict.verdict == "CONTRADICTED"
    assert "e1" in verdict.contradicting
    assert "e1" not in verdict.supporting

    supporting_evidence = [
        EvidenceItem("e2", "The method improves accuracy substantially over the baseline.", 0.8, "p1", "Results", "P1", 4),
    ]
    verdict2 = verifier._verify_heuristic("The method improves accuracy", supporting_evidence)
    assert verdict2.verdict == "SUPPORTED"
    assert "e2" in verdict2.supporting

    print("Claim verifier heuristic test passed (both CONTRADICTED and SUPPORTED paths).")


def test_claim_verifier_end_to_end():
    verifier = ClaimVerifier()
    verdict = verifier.verify("Sparse attention reduces computational cost")
    assert verdict.verdict in {"SUPPORTED", "CONTRADICTED", "NOT_ENOUGH_EVIDENCE"}
    assert verdict.supporting or verdict.contradicting or verdict.verdict == "NOT_ENOUGH_EVIDENCE"
    verifier.close()
    print("Claim verifier end-to-end test passed.")


def test_gap_analysis():
    store = MetadataStore(os.path.join(INDEX_DIR, "metadata.db"))
    analyzer = ResearchGapAnalyzer(store)
    clusters = analyzer.analyze()

    assert len(clusters) >= 1
    all_chunks = [c for cluster in clusters for c in cluster.chunks]
    assert len(all_chunks) == 2  # one Limitations chunk per sample paper
    all_papers = {p for cluster in clusters for p in cluster.paper_titles}
    assert "Sparse Attention for Efficient Transformer Inference" in all_papers
    assert "A Study of Knowledge Distillation for Small Models" in all_papers

    store.close()
    print("Gap analysis test passed.")


def test_paper_comparison():
    store = MetadataStore(os.path.join(INDEX_DIR, "metadata.db"))
    paper_ids = [p["paper_id"] for p in store.list_papers()]
    store.close()

    comparator = PaperComparator()
    cells = comparator.compare(paper_ids)

    assert len(cells) == len(paper_ids) * 3  # 3 default dimensions per paper
    dims = {c.dimension for c in cells}
    assert dims == {"Method", "Key result", "Limitation"}
    # every cell should be attributed to one of the two real papers
    for c in cells:
        assert c.paper_id in paper_ids

    # the fix under test: "Limitation" should be scoped to the actual Limitations
    # section, not whatever chunk happens to share the most generic words with
    # "What limitation does this paper report?"
    limitation_cells = [c for c in cells if c.dimension == "Limitation"]
    for c in limitation_cells:
        if c.citations:
            assert any("Limitations" in cite for cite in c.citations), (
                f"expected a Limitations-section citation, got: {c.citations}"
            )

    comparator.close()
    print("Paper comparison test passed.")


if __name__ == "__main__":
    test_knowledge_graph_build()
    test_claim_verifier_heuristic_contradicted_path()
    test_claim_verifier_end_to_end()
    test_gap_analysis()
    test_paper_comparison()
