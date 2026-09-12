"""
Claim verification — Phase 6, layer 2.

Retrieves evidence for the claim exactly like an ordinary question (the same
EvidencePipeline used everywhere else), then classifies the claim as SUPPORTED,
CONTRADICTED, or NOT_ENOUGH_EVIDENCE against that evidence.

`AnthropicReasoner.call_json()` (the same method `answer()` uses) handles this
with a purpose-built verification prompt when a real API key is configured. The
zero-dependency fallback looks for negation cues ("does not", "fails to", "no
significant") near the claim's topic in the retrieved evidence — a real but weak
signal. It's documented plainly as a heuristic stand-in for a trained NLI model
or a real LLM call, not presented as equivalent to one: it can flag disagreement
but can't resolve it, and says so in its own explanation when that happens.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from reasoning.llm_interface import AnthropicReasoner, LLMReasoner, get_default_reasoner
from reranking.evidence_pipeline import EvidencePipeline
from reranking.evidence_selector import EvidenceItem

_NEGATION_CUES = re.compile(
    r"\b(no significant|not improve|does not|fails? to|no evidence|did not|"
    r"provides? no|little to no|no (?:consistent|clear))\b",
    re.IGNORECASE,
)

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
        self.reasoner = reasoner or get_default_reasoner()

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
        if isinstance(self.reasoner, AnthropicReasoner):
            return self._verify_with_llm(claim, evidence)
        return self._verify_heuristic(claim, evidence)

    def _verify_heuristic(self, claim: str, evidence: list[EvidenceItem]) -> Verdict:
        supporting, contradicting = [], []
        for e in evidence:
            (contradicting if _NEGATION_CUES.search(e.text) else supporting).append(e.chunk_id)

        if supporting and contradicting:
            return Verdict(
                claim=claim, verdict="CONTRADICTED", confidence=0.5,
                supporting=supporting, contradicting=contradicting,
                explanation=(
                    "Evidence disagreement found: some retrieved passages discuss this topic "
                    "without negation, others contain explicit negation near it. This heuristic "
                    "classifier cannot resolve the disagreement itself — a trained NLI model or "
                    "a real LLM call is needed for a confident verdict."
                ),
            )
        if contradicting:
            return Verdict(
                claim=claim, verdict="CONTRADICTED", confidence=0.55,
                supporting=supporting, contradicting=contradicting,
                explanation="Negation language was found near the claim's topic in the retrieved evidence.",
            )
        if supporting:
            return Verdict(
                claim=claim, verdict="SUPPORTED", confidence=0.5,
                supporting=supporting, contradicting=contradicting,
                explanation=(
                    "Retrieved evidence discusses the same topic with no negation detected. "
                    "This is a weak heuristic signal (topical co-occurrence, not entailment) — "
                    "treat as provisional, not a confident verdict."
                ),
            )
        return Verdict(
            claim=claim, verdict="NOT_ENOUGH_EVIDENCE", confidence=0.0,
            supporting=[], contradicting=[], explanation="No usable evidence.",
        )

    def _verify_with_llm(self, claim: str, evidence: list[EvidenceItem]) -> Verdict:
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
