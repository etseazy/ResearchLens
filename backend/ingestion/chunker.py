"""Page-aware chunking.

Chunks never cross a page boundary, so every chunk carries exactly one page number
(needed for citations). Within a page, sentences are packed up to `chunk_tokens`,
with the last few sentences repeated at the start of the next chunk as overlap.

Token counts are estimated (words x 1.3) to avoid loading a tokenizer at chunking
time; this is close enough for sizing chunks.
"""
from __future__ import annotations

import re

from ingestion.pdf_parser import PageText
from models import Chunk

TOKENS_PER_WORD = 1.3
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\[(\"'])")


def estimate_tokens(text: str) -> int:
    return int(len(text.split()) * TOKENS_PER_WORD) + 1


def _units(page_text: str, max_tokens: int) -> list[str]:
    """Split page text into sentence-sized units, hard-splitting any oversized unit."""
    max_words = max(20, int(max_tokens / TOKENS_PER_WORD))
    units: list[str] = []
    for paragraph in page_text.split("\n\n"):
        for sentence in _SENTENCE_SPLIT.split(paragraph):
            words = sentence.split()
            if not words:
                continue
            for i in range(0, len(words), max_words):
                units.append(" ".join(words[i : i + max_words]))
    return units


def chunk_page(units: list[str], chunk_tokens: int, overlap_tokens: int) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0
    new_units = 0  # units in `current` that are not just carried-over overlap

    def flush() -> list[str]:
        chunks.append(" ".join(current))
        # carry the tail of this chunk forward as overlap
        tail: list[str] = []
        tokens = 0
        for u in reversed(current):
            t = estimate_tokens(u)
            if tokens + t > overlap_tokens:
                break
            tail.insert(0, u)
            tokens += t
        return tail

    for unit in units:
        t = estimate_tokens(unit)
        if current and current_tokens + t > chunk_tokens:
            tail = flush()
            current = tail
            current_tokens = sum(estimate_tokens(u) for u in tail)
            new_units = 0
        current.append(unit)
        current_tokens += t
        new_units += 1

    if current and new_units > 0:
        chunks.append(" ".join(current))
    return chunks


def chunk_pages(
    paper_id: str,
    pages: list[PageText],
    chunk_tokens: int = 500,
    overlap_tokens: int = 80,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        if len(page.text) < 40:  # page numbers, blank pages, image-only pages
            continue
        for text in chunk_page(_units(page.text, chunk_tokens), chunk_tokens, overlap_tokens):
            chunks.append(
                Chunk(
                    chunk_id=f"{paper_id}-c{len(chunks):04d}",
                    paper_id=paper_id,
                    page_number=page.page_number,
                    text=text,
                )
            )
    return chunks
