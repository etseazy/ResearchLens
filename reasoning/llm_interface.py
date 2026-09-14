"""
LLM reasoning — turns a selected evidence set into a structured, cited answer.

Two implementations of the same interface:

  - `AnthropicReasoner` — calls the real Anthropic Messages API directly over
    HTTPS using only the standard library (`urllib`), so no SDK dependency is
    needed. Active automatically when `ANTHROPIC_API_KEY` is set.
  - `ExtractiveReasoner` — a fully local, zero-dependency, zero-API-key fallback.
    It builds the answer and per-claim citations by extracting the lead sentence
    from each evidence item, rather than generating free text. Weaker prose than
    an LLM, but every claim is provably grounded because it's built by literally
    quoting-then-attributing the evidence, not paraphrasing it from a model's
    internal sense of the topic.

Both return a `StructuredAnswer` with the same shape, so nothing downstream
(citation engine, verification, comparison) needs to know or care which one ran.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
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
    source: str = "unknown"  # "anthropic" | "extractive"


class LLMReasoner(ABC):
    @abstractmethod
    def answer(self, query: str, evidence: list[EvidenceItem]) -> StructuredAnswer: ...


def _evidence_block(evidence: list[EvidenceItem]) -> str:
    blocks = []
    for e in evidence:
        loc = f"{e.paper_title} > {e.section}"
        if e.subsection:
            loc += f" > {e.subsection}"
        blocks.append(f"[{e.chunk_id}] ({loc}, p.{e.page})\n{e.text}")
    return "\n\n".join(blocks)


def _strip_json_fences(text: str) -> str:
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())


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


class AnthropicReasoner(LLMReasoner):
    API_URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, model: str = "claude-sonnet-4-6", api_key: str | None = None):
        self.model = model
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY not set")

    def call_json(self, prompt: str, max_tokens: int = 1024) -> dict:
        """Send a prompt, return the parsed JSON object the model responded with.
        Shared by `answer()` here and by Phase 6's claim verification, so there's
        exactly one place that knows how to talk to the API."""
        body = json.dumps(
            {
                "model": self.model,
                "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}],
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            self.API_URL,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
        except urllib.error.URLError as e:
            raise RuntimeError(f"Anthropic API call failed: {e}") from e

        text = "".join(
            block.get("text", "") for block in data.get("content", []) if block.get("type") == "text"
        )
        return json.loads(_strip_json_fences(text))

    def answer(self, query: str, evidence: list[EvidenceItem]) -> StructuredAnswer:
        prompt = _ANSWER_PROMPT.format(query=query, evidence_block=_evidence_block(evidence))
        parsed = self.call_json(prompt)
        claims = [
            Claim(
                text=c["text"],
                evidence_chunk_ids=c.get("evidence_ids", []),
                confidence=float(c.get("confidence", 0.5)),
            )
            for c in parsed.get("claims", [])
        ]
        return StructuredAnswer(
            answer=parsed.get("answer", ""),
            claims=claims,
            uncertainties=parsed.get("uncertainties", []),
            source="anthropic",
        )


class ExtractiveReasoner(LLMReasoner):
    """Zero-dependency, zero-API-key fallback: builds an answer directly from
    evidence text instead of generating free-form prose."""

    def answer(self, query: str, evidence: list[EvidenceItem]) -> StructuredAnswer:
        if not evidence:
            return StructuredAnswer(
                answer="No relevant evidence was found in the collection for this question.",
                claims=[],
                uncertainties=["No evidence retrieved."],
                source="extractive",
            )

        claims, lead_sentences = [], []
        for e in evidence:
            sentence = re.split(r"(?<=[.!?])\s+", e.text.strip())[0]
            lead_sentences.append(sentence)
            claims.append(
                Claim(
                    text=sentence,
                    evidence_chunk_ids=[e.chunk_id],
                    # more independently-retrieved evidence nudges confidence up,
                    # capped well below 1.0 since this is extraction, not verified entailment
                    confidence=round(min(0.5 + 0.05 * len(evidence), 0.85), 2),
                )
            )

        uncertainties = []
        if len(evidence) < 2:
            uncertainties.append("Only one evidence passage was found; treat this answer as provisional.")

        return StructuredAnswer(
            answer=" ".join(lead_sentences[:3]),
            claims=claims,
            uncertainties=uncertainties,
            source="extractive",
        )


class OpenAICompatibleReasoner(LLMReasoner):
    """Generic OpenAI-compatible reasoner: works with OmniRoute, real OpenAI, 
    Anthropic's API, or any service that speaks the OpenAI API format.
    
    OmniRoute is the primary use case — it runs locally at http://localhost:20128/v1
    and handles smart routing, fallbacks, and load balancing across 290+ LLM providers.
    """
    
    def __init__(self, 
                 base_url: str | None = None, 
                 api_key: str | None = None,
                 model: str | None = None):
        self.base_url = base_url or os.environ.get("LLM_BASE_URL", "http://localhost:20128/v1")
        self.api_key = api_key or os.environ.get("LLM_API_KEY", "default")
        self.model = model or os.environ.get("LLM_MODEL", "auto")

    def call_json(self, prompt: str, max_tokens: int = 1024) -> dict:
        """Call an OpenAI-compatible endpoint with retries and robust response handling."""

        body = json.dumps(
            {
                "model": self.model,
                "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}],
            }
        ).encode("utf-8")

        last_error = None

        for attempt in range(3):
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                },
                method="POST",
            )

            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = json.loads(resp.read())

                choices = data.get("choices", [])
                if not choices:
                    raise RuntimeError("LLM returned no choices")

                message = choices[0].get("message") or {}
                text = message.get("content")

                # Some OmniRoute providers can occasionally return an empty/null
                # content field. Retry instead of crashing the whole question.
                if not text or not text.strip():
                    raise RuntimeError("LLM returned empty response content")

                cleaned = _strip_json_fences(text)

                try:
                    return json.loads(cleaned)
                except json.JSONDecodeError as e:
                    # Some providers occasionally add a little prose around JSON.
                    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
                    if match:
                        return json.loads(match.group(0))
                    raise RuntimeError(
                        f"LLM returned invalid JSON: {cleaned[:300]}"
                    ) from e

            except Exception as e:
                last_error = e

                if attempt < 2:
                    import time
                    time.sleep(1.5 * (attempt + 1))
                else:
                    break

        raise RuntimeError(
            f"LLM call failed after 3 attempts: {last_error}"
        ) from last_error

    def answer(self, query: str, evidence: list[EvidenceItem]) -> StructuredAnswer:
        prompt = _ANSWER_PROMPT.format(query=query, evidence_block=_evidence_block(evidence))
        parsed = self.call_json(prompt)
        claims = [
            Claim(
                text=c["text"],
                evidence_chunk_ids=c.get("evidence_ids", []),
                confidence=float(c.get("confidence", 0.5)),
            )
            for c in parsed.get("claims", [])
        ]
        return StructuredAnswer(
            answer=parsed.get("answer", ""),
            claims=claims,
            uncertainties=parsed.get("uncertainties", []),
            source="openai-compatible",
        )


def get_default_reasoner() -> LLMReasoner:
    """Tries reasoners in order: OmniRoute → Anthropic API → Extractive (local).
    
    OmniRoute (http://localhost:20128/v1) is preferred if running.
    If not available, tries the real Anthropic API.
    Falls back to fully local ExtractiveReasoner if neither is configured.
    """
    # Try OmniRoute first (preferred, handles all fallbacks automatically)
    omniroute_url = os.environ.get("LLM_BASE_URL", "http://localhost:20128/v1")
    try:
        # Quick ping to see if OmniRoute is running
        omniroute_key = os.environ.get("LLM_API_KEY", "default")
        req = urllib.request.Request(
            f"{omniroute_url}/models",
            headers={"Authorization": f"Bearer {omniroute_key}"}
        )
        with urllib.request.urlopen(req, timeout=2) as _:
            return OpenAICompatibleReasoner(base_url=omniroute_url)
    except Exception:
        pass

    # Fall back to Anthropic API if key is set
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return AnthropicReasoner()
        except Exception:
            pass

    # Last resort: local extractive reasoner (zero dependencies, zero cost)
    return ExtractiveReasoner()
