"""
AnswerPipeline — the Phase 4 -> Phase 5 integration point, and the main
"ask a question" entrypoint for the whole system.

    query -> EvidencePipeline.get_evidence()   (Phase 3 retrieval + Phase 4 rerank/select)
          -> LLMReasoner.answer()               (Phase 5 reasoning)
          -> CitationEngine.process()           (Phase 5 citation validation)

Phase 6's verification, comparison, and gap-analysis features call this same
pipeline (or its constituent pieces) under the hood — they are new prompts and
new ways of slicing evidence, not a new pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass

from reasoning.citation_engine import CitationEngine, FormattedClaim
from reasoning.llm_interface import LLMReasoner, get_default_reasoner
from reranking.evidence_pipeline import EvidencePipeline


@dataclass
class Answer:
    query: str
    answer_text: str
    claims: list[FormattedClaim]
    uncertainties: list[str]
    source: str  # "anthropic" | "extractive"
    evidence_count: int


class AnswerPipeline:
    def __init__(self, index_dir: str | None = None, reasoner: LLMReasoner | None = None):
        self.evidence_pipeline = EvidencePipeline(index_dir)
        self.reasoner = reasoner or get_default_reasoner()
        self.citation_engine = CitationEngine(self.evidence_pipeline.retriever.store)

    def close(self):
        self.evidence_pipeline.close()

    def ask(self, query: str, k: int = 5) -> Answer:
        evidence = self.evidence_pipeline.get_evidence(query, k=k)
        structured = self.reasoner.answer(query, evidence)
        formatted_claims = self.citation_engine.process(structured, evidence)
        return Answer(
            query=query,
            answer_text=structured.answer,
            claims=formatted_claims,
            uncertainties=structured.uncertainties,
            source=structured.source,
            evidence_count=len(evidence),
        )
