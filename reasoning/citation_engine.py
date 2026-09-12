"""
CitationEngine — validates and formats citations produced by the reasoning layer.

Two responsibilities, both about trust rather than presentation:

  1. Integrity check: every chunk_id a claim cites must actually be one of the
     chunk_ids in the evidence set that was handed to the reasoner. An LLM (or a
     bug in the extractive fallback) citing a chunk it was never shown is exactly
     the failure mode this whole architecture exists to prevent, so it's checked
     explicitly here rather than assumed away.
  2. Formatting: turns a bare chunk_id into a human-readable citation resolved
     against the metadata store, e.g. "[Paper Title, Method, p.4]".
"""

from __future__ import annotations

from dataclasses import dataclass

from reasoning.llm_interface import StructuredAnswer
from reranking.evidence_selector import EvidenceItem
from storage.metadata_store import MetadataStore


@dataclass
class FormattedClaim:
    text: str
    citations: list[str]
    confidence: float
    valid: bool  # False if any cited chunk_id wasn't in the evidence set shown to the reasoner


class CitationEngine:
    def __init__(self, store: MetadataStore):
        self.store = store

    def format_citation(self, chunk_id: str) -> str:
        chunk = self.store.get_chunk(chunk_id)
        if chunk is None:
            return f"[unresolvable: {chunk_id}]"
        loc = f"{chunk.paper_title}, {chunk.section}"
        if chunk.subsection:
            loc += f" > {chunk.subsection}"
        return f"[{loc}, p.{chunk.page}]"

    def process(self, answer: StructuredAnswer, evidence: list[EvidenceItem]) -> list[FormattedClaim]:
        evidence_ids = {e.chunk_id for e in evidence}
        formatted = []
        for claim in answer.claims:
            valid = all(cid in evidence_ids for cid in claim.evidence_chunk_ids)
            citations = [
                self.format_citation(cid) for cid in claim.evidence_chunk_ids if cid in evidence_ids
            ]
            formatted.append(
                FormattedClaim(
                    text=claim.text, citations=citations, confidence=claim.confidence, valid=valid
                )
            )
        return formatted
