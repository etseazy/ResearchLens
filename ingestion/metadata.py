"""
Metadata extraction: title and authors.

Heuristic approach (good enough for phase 1, swappable later for a proper
title/author extraction model or Grobid-style service):

- Title: the line(s) on page 1 with the largest font size, above everything else,
  before the abstract/authors block.
- Authors: the block of lines immediately below the title, before "Abstract" appears,
  filtered to look like name lines (short, comma/and-separated, no long sentences).
"""

from __future__ import annotations

import re

from .parser import ParsedDocument, Word

_ABSTRACT_RE = re.compile(r"^\s*abstract\b", re.IGNORECASE)


def _group_words_into_lines(words: list[Word], y_tol: float = 2.5) -> list[list[Word]]:
    """Group words on a page into visual lines based on vertical position."""
    lines: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w.top, w.x0)):
        placed = False
        for line in lines:
            if abs(line[0].top - w.top) <= y_tol:
                line.append(w)
                placed = True
                break
        if not placed:
            lines.append([w])
    lines.sort(key=lambda line: line[0].top)
    for line in lines:
        line.sort(key=lambda w: w.x0)
    return lines


def _looks_like_author_line(text: str) -> bool:
    if len(text) > 200:
        return False
    if text.strip().endswith("."):
        return False
    # crude signal: name lines are short-ish and often contain commas/"and"/superscript digits
    word_count = len(text.split())
    return 1 <= word_count <= 25


class MetadataExtractor:
    def extract(self, doc: ParsedDocument) -> tuple[str, list[str]]:
        if not doc.pages or not doc.pages[0].words:
            return "Untitled", []

        page0 = doc.pages[0]
        lines = _group_words_into_lines(page0.words)
        if not lines:
            return "Untitled", []

        max_size = max(w.size for w in page0.words)
        # Title = leading lines whose words are close to the max font size on the page
        title_lines: list[str] = []
        i = 0
        while i < len(lines):
            line_words = lines[i]
            line_text = " ".join(w.text for w in line_words)
            avg_size = sum(w.size for w in line_words) / len(line_words)
            if avg_size >= max_size - 0.5:
                title_lines.append(line_text)
                i += 1
            else:
                break
        title = " ".join(title_lines).strip() or "Untitled"

        # Authors = lines after the title, before "Abstract", that look like names
        authors: list[str] = []
        for line_words in lines[i:]:
            line_text = " ".join(w.text for w in line_words).strip()
            if not line_text:
                continue
            if _ABSTRACT_RE.match(line_text):
                break
            if _looks_like_author_line(line_text):
                # split on common separators
                parts = re.split(r",|\band\b|;", line_text)
                for p in parts:
                    p = p.strip(" .*†‡0123456789")
                    if p and len(p.split()) <= 5:
                        authors.append(p)
            else:
                # stop at the first line that doesn't look like an author/affiliation line
                if authors:
                    break

        # de-dup while preserving order
        seen = set()
        deduped = []
        for a in authors:
            if a.lower() not in seen:
                seen.add(a.lower())
                deduped.append(a)

        return title, deduped
