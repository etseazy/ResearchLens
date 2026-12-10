"""Citation validation.

The LLM's citations are never trusted. After generation we:
  1. parse every [n] marker,
  2. drop markers that do not map to a supplied evidence item,
  3. check that each cited sentence is actually supported by the passages it cites
     (share of the sentence's content words found in those passages),
  4. flag uncited factual sentences,
  5. report insufficient evidence when no valid, supported citation remains.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from generation.prompts import INSUFFICIENT_MESSAGE
from models import EvidenceItem, UnverifiedStatement
from retrieval.bm25 import tokenize

_MARKER = re.compile(r"\[\s*(\d+(?:\s*(?:,|;|-|–)\s*\d+)*)\s*\]")
_MARKER_ONLY = re.compile(r"^(?:\s*\[[\d\s,;\-–]+\])+[.!?]?\s*$")
_MIN_JUDGEABLE_WORDS = 3
_MIN_FACTUAL_WORDS = 5


@dataclass
class VerificationResult:
    status: str  # verified | partially_verified | insufficient_evidence
    text: str
    citations_used: list[int] = field(default_factory=list)
    removed_invalid: list[int] = field(default_factory=list)
    unverified: list[UnverifiedStatement] = field(default_factory=list)


def _expand(marker_body: str) -> list[int]:
    numbers: list[int] = []
    for part in re.split(r"[,;]", marker_body):
        part = part.strip()
        rng = re.split(r"[-–]", part)
        if len(rng) == 2 and rng[0].strip().isdigit() and rng[1].strip().isdigit():
            a, b = int(rng[0]), int(rng[1])
            numbers.extend(range(a, b + 1) if 0 <= b - a < 10 else [a, b])
        elif part.isdigit():
            numbers.append(int(part))
    return numbers


def _split_sentences(text: str) -> list[str]:
    pieces = re.split(r"(?<=[.!?])\s+", text.strip())
    sentences: list[str] = []
    for piece in pieces:
        if sentences and _MARKER_ONLY.match(piece):  # ". [1]" -> attach to previous sentence
            sentences[-1] += " " + piece.strip()
        elif piece:
            sentences.append(piece)
    return sentences


def _content_words(text: str) -> set[str]:
    return {t.rstrip("s") for t in tokenize(text) if len(t) >= 4 and not t.isdigit()}


def _support(sentence: str, passages: list[str]) -> float:
    words = _content_words(_MARKER.sub("", sentence))
    if len(words) < _MIN_JUDGEABLE_WORDS:
        return 1.0  # too short to judge; do not penalise
    passage_words: set[str] = set()
    for p in passages:
        passage_words |= _content_words(p)
    return len(words & passage_words) / len(words)


def _tidy(sentence: str) -> str:
    sentence = re.sub(r"\s+([.,;:!?])", r"\1", sentence)
    return re.sub(r"\s{2,}", " ", sentence).strip()


def verify_citations(answer: str, evidence: list[EvidenceItem], support_threshold: float = 0.3) -> VerificationResult:
    by_id = {e.citation_id: e for e in evidence}
    removed: list[int] = []
    unverified: list[UnverifiedStatement] = []
    out_sentences: list[str] = []
    used: list[int] = []

    for sentence in _split_sentences(answer):
        cited = [n for m in _MARKER.finditer(sentence) for n in _expand(m.group(1))]
        valid = list(dict.fromkeys(n for n in cited if n in by_id))
        removed.extend(n for n in cited if n not in by_id)

        def rewrite(match: re.Match) -> str:
            keep = [n for n in dict.fromkeys(_expand(match.group(1))) if n in by_id]
            return "".join(f"[{n}]" for n in keep)

        cleaned = _tidy(_MARKER.sub(rewrite, sentence))
        bare = _MARKER.sub("", cleaned).strip()

        if valid:
            support = _support(bare, [by_id[n].text for n in valid])
            if support < support_threshold:
                unverified.append(UnverifiedStatement(
                    text=bare,
                    reason=f"Only {support:.0%} of its key terms appear in the cited passage(s); citation not verified.",
                ))
                out_sentences.append(bare)  # keep the words but drop the unverified citation
            else:
                used.extend(valid)
                out_sentences.append(cleaned)
        else:
            if len(_content_words(bare)) >= _MIN_FACTUAL_WORDS:
                unverified.append(UnverifiedStatement(text=bare, reason="No citation supports this statement."))
            out_sentences.append(bare)

    used = sorted(set(used))
    if not used:
        return VerificationResult(
            status="insufficient_evidence",
            text=INSUFFICIENT_MESSAGE,
            removed_invalid=sorted(set(removed)),
        )
    return VerificationResult(
        status="partially_verified" if unverified else "verified",
        text=" ".join(s for s in out_sentences if s),
        citations_used=used,
        removed_invalid=sorted(set(removed)),
        unverified=unverified,
    )
