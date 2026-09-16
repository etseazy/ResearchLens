"""
Low-level PDF parsing.

Responsibility: turn a PDF into per-page "words" carrying position and font size.
This is deliberately dumb and mechanical — no section logic lives here. Everything
that interprets *meaning* from layout (headings, sections, tables) lives in the
modules that consume this output. Keeping the layers separate means we can swap the
underlying PDF library later without touching section/chunk logic.
"""

from __future__ import annotations

from dataclasses import dataclass

import pdfplumber


@dataclass
class Word:
    text: str
    page: int
    x0: float
    x1: float
    top: float
    bottom: float
    size: float          # font size, used later to detect headings
    fontname: str = ""


@dataclass
class ParsedPage:
    page_number: int
    width: float
    height: float
    words: list[Word]
    raw_text: str


@dataclass
class ParsedDocument:
    source_file: str
    num_pages: int
    pages: list[ParsedPage]

    @property
    def full_text(self) -> str:
        return "\n".join(p.raw_text for p in self.pages)


class PDFParser:
    """Extracts raw text + layout (position, font size) from a PDF."""

    def parse(self, path: str) -> ParsedDocument:
        pages: list[ParsedPage] = []
        with pdfplumber.open(path) as pdf:
            for i, page in enumerate(pdf.pages):
                raw_words = page.extract_words(
                    extra_attrs=["size", "fontname"], use_text_flow=False
                )
                words = [
                    Word(
                        text=w["text"],
                        page=i,
                        x0=w["x0"],
                        x1=w["x1"],
                        top=w["top"],
                        bottom=w["bottom"],
                        size=round(float(w.get("size", 0.0)), 1),
                        fontname=w.get("fontname", ""),
                    )
                    for w in raw_words
                ]
                pages.append(
                    ParsedPage(
                        page_number=i,
                        width=page.width,
                        height=page.height,
                        words=words,
                        raw_text=page.extract_text() or "",
                    )
                )
        return ParsedDocument(source_file=path, num_pages=len(pages), pages=pages)
