"""
LLM reasoning — turns a selected evidence set into a structured, cited answer.

Uses ONLY a local Qwen3-14B-4bit model via mlx-lm.
No remote APIs, no fallbacks, no provider routing.

The model is loaded once on first use and reused for all subsequent queries.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from reranking.evidence_selector import EvidenceItem


@dataclass
class Claim:
    text: str
    evidence_chunk_ids: list[str]
    confidence: float


@dataclass
class StructuredAnswer:
    answer: str
    claims: list[Claim]
    uncertainties: list[str] = field(default_factory=list)
    source: str = "qwen-local"  # identifies this as local Qwen reasoning


class LLMReasoner(ABC):
    @abstractmethod
    def answer(self, query: str, evidence: list[EvidenceItem]) -> StructuredAnswer: ...


def _evidence_block(evidence: list[EvidenceItem]) -> str:
    """Format evidence items for the prompt."""
    blocks = []
    for e in evidence:
        loc = f"{e.paper_title} > {e.section}"
        if e.subsection:
            loc += f" > {e.subsection}"
        blocks.append(f"[{e.chunk_id}] ({loc}, p.{e.page})\n{e.text}")
    return "\n\n".join(blocks)


def _strip_json_fences(text: str) -> str:
    """Remove markdown code fences from response."""
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())


def _extract_json_from_response(text: str) -> str:
    """
    Extract JSON from response that may contain thinking blocks or other text.
    Returns the JSON string, or raises ValueError if no valid JSON found.
    """
    # Remove thinking blocks if present
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    
    # Strip markdown fences
    text = _strip_json_fences(text)
    
    # Try to find JSON object
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return match.group(0)
    
    raise ValueError(f"No JSON found in response: {text[:200]}")


_ANSWER_PROMPT = """You are a scientific literature assistant. Answer the user's question using ONLY the evidence provided below. Do not use outside knowledge.

QUESTION:
{query}

EVIDENCE:
{evidence_block}

Respond with ONLY a JSON object (no markdown fences, no preamble) in exactly this shape:
{{
  "answer": "<2-4 sentence answer to the question>",
  "claims": [
    {{"text": "<a specific claim from the answer>", "evidence_ids": ["<chunk_id>", ...], "confidence": <0.0-1.0>}}
  ],
  "uncertainties": ["<anything the evidence doesn't fully resolve, if any>"]
}}

Every claim's evidence_ids must be chunk_ids that appear in the EVIDENCE section above. If the evidence is insufficient to answer, say so in "answer" and leave "claims" sparse rather than inventing support."""


class LocalQwenReasoner(LLMReasoner):
    """
    Local Qwen3-14B-4bit reasoner using mlx-lm.
    
    Model is loaded once on first use and cached for subsequent calls.
    No external APIs, no remote inference, no fallbacks.
    """
    
    MODEL_ID = "mlx-community/Qwen3-14B-4bit"
    
    def __init__(self):
        """Initialize (model loads lazily on first answer() call)."""
        self.model = None
        self.tokenizer = None
        self._loaded = False
    
    def _ensure_loaded(self) -> None:
        """Load the model and tokenizer if not already loaded."""
        if self._loaded:
            return
        
        try:
            from mlx_lm import load
        except ImportError:
            raise RuntimeError(
                "mlx-lm not installed. Install it with: uv add mlx-lm"
            )
        
        try:
            self.model, self.tokenizer = load(self.MODEL_ID)
            self._loaded = True
        except Exception as e:
            raise RuntimeError(
                f"Failed to load Qwen model '{self.MODEL_ID}': {e}\n"
                "Make sure the model is downloaded and accessible."
            ) from e
    
    def _generate(self, prompt: str, max_tokens: int = 4096) -> str:
        """
        Generate response from Qwen model.
        
        Args:
            prompt: Input prompt
            max_tokens: Maximum tokens to generate
            
        Returns:
            Generated text
        """
        self._ensure_loaded()
        
        try:
            from mlx_lm import generate
        except ImportError:
            raise RuntimeError("mlx-lm not installed")
        
        try:
            response = generate(
                self.model,
                self.tokenizer,
                prompt=prompt,
                max_tokens=max_tokens,
                verbose=False,
            )
            return response
        except Exception as e:
            raise RuntimeError(f"Model generation failed: {e}") from e
    
    def call_json(self, prompt: str, max_tokens: int = 1024) -> dict:
        """
        Generate JSON response from a prompt.
        
        Used by Phase 6 verification and comparison modules.
        
        Args:
            prompt: Input prompt
            max_tokens: Maximum tokens for generation
            
        Returns:
            Parsed JSON dict
        """
        response = self._generate(prompt, max_tokens=max_tokens)
        
        try:
            json_str = _extract_json_from_response(response)
            return json.loads(json_str)
        except (ValueError, json.JSONDecodeError) as e:
            raise RuntimeError(
                f"Model did not return valid JSON: {str(e)}\n"
                f"Response: {response[:500]}"
            ) from e
    
    def answer(self, query: str, evidence: list[EvidenceItem]) -> StructuredAnswer:
        """
        Answer a question using local Qwen reasoning.
        
        Args:
            query: The research question
            evidence: List of EvidenceItem objects to ground the answer in
            
        Returns:
            StructuredAnswer with answer, claims, and uncertainties
        """
        if not evidence:
            return StructuredAnswer(
                answer="No relevant evidence was found to answer this question.",
                claims=[],
                uncertainties=["No evidence retrieved."],
                source="qwen-local",
            )
        
        # Build prompt
        prompt = _ANSWER_PROMPT.format(
            query=query,
            evidence_block=_evidence_block(evidence)
        )
        
        # Generate response
        try:
            response = self._generate(prompt, max_tokens=4096)
        except Exception as e:
            raise RuntimeError(f"Failed to generate answer: {e}") from e
        
        # Extract and parse JSON
        try:
            json_str = _extract_json_from_response(response)
            parsed = json.loads(json_str)
        except (ValueError, json.JSONDecodeError) as e:
            raise RuntimeError(
                f"Model did not return valid JSON: {str(e)}\n"
                f"Response: {response[:500]}"
            ) from e
        
        # Extract answer
        answer_text = parsed.get("answer", "")
        if not answer_text or not answer_text.strip():
            raise RuntimeError("Model returned empty answer")
        
        # Validate and extract claims
        claims = []
        provided_chunk_ids = {e.chunk_id for e in evidence}
        
        for c in parsed.get("claims", []):
            # Validate that cited evidence IDs are real
            cited_ids = c.get("evidence_ids", [])
            valid_ids = [cid for cid in cited_ids if cid in provided_chunk_ids]
            
            if not valid_ids:
                # Skip claims with no valid citations
                continue
            
            claims.append(
                Claim(
                    text=c.get("text", ""),
                    evidence_chunk_ids=valid_ids,
                    confidence=float(c.get("confidence", 0.5)),
                )
            )
        
        return StructuredAnswer(
            answer=answer_text,
            claims=claims,
            uncertainties=parsed.get("uncertainties", []),
            source="qwen-local",
        )
