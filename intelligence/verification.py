"""
Claim verification — Phase 6, layer 2.

Retrieves evidence for the claim exactly like an ordinary question (the same
EvidencePipeline used everywhere else), then classifies the claim as SUPPORTED,
CONTRADICTED, or NOT_ENOUGH_EVIDENCE against that evidence using local Qwen reasoning.
"""

from __future__ import annotations

from dataclasses import dataclass

from reasoning.llm_interface import LLMReasoner, LocalQwenReasoner
from reranking.evidence_pipeline import EvidencePipeline
from reranking.evidence_selector import EvidenceItem

_VERIFY_PROMPT = """You are verifying a scientific claim against evidence. Use ONLY the evidence below — no outside knowledge.

CLAIM: {claim}

EVIDENCE:
{evidence_block}

Respond with ONLY JSON in exactly this shape:
{{"verdict": "SUPPORTED"|"CONTRADICTED"|"NOT_ENOUGH_EVIDENCE", "confidence": 0.0-1.0, "supporting_ids": ["<chunk_id>", ...], "contradicting_ids": ["<chunk_id>", ...], "explanation": "<1-2 sentences>"}}"""


@dataclass
class Verdict:
    claim: str
    verdict: str  # "SUPPORTED" | "CONTRADICTED" | "NOT_ENOUGH_EVIDENCE"
    confidence: float
    supporting: list[str]
    contradicting: list[str]
    explanation: str


def _evidence_block(evidence: list[EvidenceItem]) -> str:
    return "\n\n".join(f"[{e.chunk_id}] ({e.paper_title} > {e.section})\n{e.text}" for e in evidence)


class ClaimVerifier:
    def __init__(self, index_dir: str | None = None, reasoner: LLMReasoner | None = None):
        self.evidence_pipeline = EvidencePipeline(index_dir)
        self.reasoner = reasoner or LocalQwenReasoner()

    def close(self):
        self.evidence_pipeline.close()

    def verify(self, claim: str, k: int = 6) -> Verdict:
        evidence = self.evidence_pipeline.get_evidence(claim, k=k)
        if not evidence:
            return Verdict(
                claim=claim,
                verdict="NOT_ENOUGH_EVIDENCE",
                confidence=0.0,
                supporting=[],
                contradicting=[],
                explanation="No relevant evidence was retrieved for this claim.",
            )
        
        # Use local Qwen LLM for verification
        prompt = _VERIFY_PROMPT.format(claim=claim, evidence_block=_evidence_block(evidence))
        parsed = self.reasoner.call_json(prompt, max_tokens=512)
        
        return Verdict(
            claim=claim,
            verdict=parsed.get("verdict", "NOT_ENOUGH_EVIDENCE"),
            confidence=float(parsed.get("confidence", 0.0)),
            supporting=parsed.get("supporting_ids", []),
            contradicting=parsed.get("contradicting_ids", []),
            explanation=parsed.get("explanation", ""),
        )
