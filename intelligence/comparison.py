"""
Paper comparison — Phase 6, layer 3.

Given a list of paper_ids and a set of comparison dimensions, reranks each
paper's own chunks against each dimension's question, and asks the reasoner to
answer from just that paper's top-scoring chunks. Comparison is several
paper-restricted Q&A calls assembled into a table, not a new retrieval
mechanism — every cell carries its own citation exactly like a normal answer.
"""

from __future__ import annotations

from dataclasses import dataclass

from reasoning.citation_engine import CitationEngine
from reasoning.llm_interface import LLMReasoner, get_default_reasoner
from reranking.evidence_pipeline import EvidencePipeline
from reranking.evidence_selector import EvidenceItem

DEFAULT_DIMENSIONS = {
    # dimension -> (question asked of the reasoner, section names to prefer when
    # scoping evidence — using the structure Phase 1 already tagged every chunk
    # with, rather than relying purely on lexical overlap between a generic
    # question and the passage. "What limitation does this paper report?" shares
    # almost no vocabulary with the actual limitation text, so without this hint
    # the reranker can pick an unrelated chunk that happens to share more common
    # words. Falls back to all of the paper's chunks if no chunk is tagged with
    # a preferred section.
    "Method": ("What method or approach does this paper propose?", ["Method"]),
    "Key result": ("What is the main experimental result or finding reported?", ["Experiments"]),
    "Limitation": ("What limitation does this paper report?", ["Limitations"]),
}


@dataclass
class ComparisonCell:
    dimension: str
    paper_id: str
    paper_title: str
    text: str
    citations: list[str]


class PaperComparator:
    def __init__(self, index_dir: str | None = None, reasoner: LLMReasoner | None = None):
        self.evidence_pipeline = EvidencePipeline(index_dir)
        self.reasoner = reasoner or get_default_reasoner()
        self.citation_engine = CitationEngine(self.evidence_pipeline.retriever.store)

    def close(self):
        self.evidence_pipeline.close()

    def compare(
        self, paper_ids: list[str], dimensions: dict[str, tuple[str, list[str]]] | None = None, k_per_dim: int = 2
    ) -> list[ComparisonCell]:
        dimensions = dimensions or DEFAULT_DIMENSIONS
        cells = []
        for paper_id in paper_ids:
            paper = self.evidence_pipeline.retriever.store.get_paper(paper_id)
            title = paper["title"] if paper else paper_id
            for dim_name, (dim_query, preferred_sections) in dimensions.items():
                evidence = self._evidence_within_paper(
                    dim_query, paper_id, k=k_per_dim, preferred_sections=preferred_sections
                )
                if not evidence:
                    cells.append(ComparisonCell(dim_name, paper_id, title, "(no evidence found)", []))
                    continue
                structured = self.reasoner.answer(dim_query, evidence)
                formatted = self.citation_engine.process(structured, evidence)
                citations = [c for claim in formatted for c in claim.citations]
                cells.append(ComparisonCell(dim_name, paper_id, title, structured.answer, citations))
        return cells

    def _evidence_within_paper(
        self, query: str, paper_id: str, k: int, preferred_sections: list[str] | None = None
    ) -> list[EvidenceItem]:
        """Reranks only this paper's own chunks against the dimension query. If
        `preferred_sections` is given and the paper actually has chunks tagged
        with one of those section names, scope to those first — structure beats
        lexical overlap for a generic dimension question. Falls back to the
        paper's full chunk set (and plain reranking) if no chunk matches."""
        chunks = self.evidence_pipeline.retriever.store.get_chunks(paper_id=paper_id)
        if preferred_sections:
            scoped = [c for c in chunks if c.section in preferred_sections]
            if scoped:
                chunks = scoped

        scored = [(c, self.evidence_pipeline.reranker.score(query, c.text)) for c in chunks]
        scored.sort(key=lambda x: -x[1])
        return [
            EvidenceItem(
                chunk_id=c.chunk_id, text=c.text, relevance=score, paper_id=c.paper_id,
                section=c.section, paper_title=c.paper_title or "", page=c.page,
                subsection=c.subsection,
            )
            for c, score in scored[:k]
            if score > 0 or preferred_sections  # keep section-scoped picks even if lexical score is 0
        ]
