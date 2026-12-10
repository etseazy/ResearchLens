"""Unit tests for the deterministic parts of the pipeline (no models, no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fitz

from generation.citation_verifier import verify_citations
from ingestion.chunker import chunk_pages, estimate_tokens
from ingestion.pdf_parser import parse_pdf
from models import EvidenceItem, Paper
from retrieval.bm25 import tokenize
from retrieval.hybrid import reciprocal_rank_fusion
from services.citation_service import CitationService


def ev(n, text):
    return EvidenceItem(citation_id=n, chunk_id=f"c{n}", paper_id="p", title="T", page=n, text=text, score=0.9, raw_score=3.0)


def test_rrf_rewards_agreement():
    fused = reciprocal_rank_fusion([[1, 2, 3], [3, 1, 4]], k=60)
    order = [i for i, _ in fused]
    assert order[:2] == [1, 3]  # ranked by both lists
    assert abs(dict(fused)[1] - (1 / 61 + 1 / 62)) < 1e-9


def test_bm25_tokenizer_keeps_compound_terms():
    toks = tokenize("The all-MiniLM-L6-v2 model")
    assert "all-minilm-l6-v2" in toks and "minilm" in toks and "the" not in toks


def _make_pdf(path, pages):
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(50, 50, 550, 780), text, fontsize=11)
    doc.save(path)


def test_extraction_and_chunking_preserve_pages(tmp_path):
    sentence = "Sentence embeddings map text to dense vectors for semantic search. "
    pdf = tmp_path / "p.pdf"
    _make_pdf(pdf, [sentence * 12, "Second page discusses BM25 lexical retrieval in detail. " * 10])
    parsed = parse_pdf(pdf)
    assert parsed.page_count == 2
    chunks = chunk_pages("abc", parsed.pages, chunk_tokens=120, overlap_tokens=30)
    assert {c.page_number for c in chunks} == {1, 2}
    assert all(c.paper_id == "abc" and c.text for c in chunks)
    assert all(estimate_tokens(c.text) <= 160 for c in chunks)
    assert "BM25" in " ".join(c.text for c in chunks if c.page_number == 2)


def test_title_extraction_ignores_arxiv_watermark(tmp_path):
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((160, 150), "Attention Is All You Need", fontsize=17.2)
    page.insert_text((130, 220), "arXiv:1706.03762v7 [cs.CL] 2 Aug 2023", fontsize=20)
    page.insert_textbox(
        fitz.Rect(50, 300, 545, 780),
        "The Transformer is based solely on attention mechanisms. " * 12,
        fontsize=11,
    )
    pdf = tmp_path / "arxiv-watermark.pdf"
    doc.save(pdf)
    doc.close()

    assert parse_pdf(pdf).title == "Attention Is All You Need"


def test_verifier_removes_invalid_and_flags_unsupported():
    evidence = [ev(1, "Sentence-BERT uses siamese and triplet network structures to derive sentence embeddings.")]
    answer = (
        "Sentence-BERT uses siamese and triplet networks to derive sentence embeddings [1][4]. "
        "It was trained on quantum hardware clusters exclusively [1]."
    )
    r = verify_citations(answer, evidence, 0.3)
    assert r.removed_invalid == [4]
    assert r.citations_used == [1]
    assert r.status == "partially_verified"
    assert len(r.unverified) == 1 and "quantum" in r.unverified[0].text


def test_verifier_reports_insufficient_when_nothing_valid():
    r = verify_citations("Made up claim about transformers and attention heads [9].", [ev(1, "unrelated text")], 0.3)
    assert r.status == "insufficient_evidence" and r.removed_invalid == [9]


def test_citations_never_invent_fields():
    c = CitationService().build(Paper(id="x", title="A Title", filename="a.pdf"))
    assert set(c.missing_fields) == {"authors", "year", "venue (journal or conference)", "DOI"}
    assert "[Authors unavailable]" in c.ieee and "[Year unavailable]" in c.ieee
    full = CitationService().build(
        Paper(id="x", title="A Title", authors=["Nils Reimers", "Iryna Gurevych"], year="2019",
              venue="EMNLP", doi="10.18653/v1/D19-1410", filename="a.pdf")
    )
    assert full.ieee.startswith('N. Reimers and I. Gurevych, "A Title,"')
    assert full.apa.startswith("Reimers, N., & Gurevych, I. (2019).")
    assert full.mla.startswith('Reimers, Nils, and Iryna Gurevych.')


def test_citations_use_arxiv_id_when_no_doi_or_venue():
    c = CitationService().build(
        Paper(id="x", title="A Title", authors=["Ada Lovelace"], year="2023", arxiv_id="2301.00001", filename="a.pdf")
    )
    assert "venue (journal or conference)" not in c.missing_fields
    assert "DOI" not in c.missing_fields
    assert "arXiv:2301.00001" in c.ieee
    assert "arxiv.org/abs/2301.00001" in c.ieee


def test_search_service_reports_unconfigured_without_a_network_call():
    from services.search_service import SearchProvider, SearchService

    class Unconfigured(SearchProvider):
        name = "semantic_scholar"
        configured = False
        def search(self, query, limit):
            raise AssertionError("must not call the provider when unconfigured")

    result = SearchService(settings=None, provider=Unconfigured()).search("transformers")
    assert result.configured is False and result.results == [] and "awaiting configuration" in result.message
