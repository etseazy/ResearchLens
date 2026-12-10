"""Page-aware PDF text extraction with PyMuPDF, plus best-effort bibliographic metadata.

Metadata is only ever *extracted* from the document. Nothing is guessed: when a
field cannot be found it is left empty and the citation generator marks it as
unavailable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24.3
except ImportError:  # older releases only expose `fitz`
    import fitz

from errors import ExtractionError

MIN_TOTAL_CHARS = 200  # below this the PDF is almost certainly scanned images


@dataclass
class PageText:
    page_number: int  # 1-based, as printed in citations
    text: str


@dataclass
class ParsedPdf:
    pages: list[PageText]
    page_count: int
    title: Optional[str] = None
    authors: list[str] = field(default_factory=list)
    year: Optional[str] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    abstract: Optional[str] = None


def _clean_block(text: str) -> str:
    text = text.replace("\u00ad", "")
    text = re.sub(r"([a-z])-\n([a-z])", r"\1\2", text)  # re-join words hyphenated at line end
    text = re.sub(r"\s*\n\s*", " ", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def _page_text(page: "fitz.Page") -> str:
    blocks = page.get_text("blocks", sort=True)
    paragraphs = [_clean_block(b[4]) for b in blocks if b[6] == 0]  # b[6] == 0 -> text block
    return "\n\n".join(p for p in paragraphs if p)


_JUNK_TITLE = re.compile(r"^(microsoft word|untitled|\s*$)|\.(docx?|tex|pdf|dvi|ps)$", re.I)
_ARXIV_HEADER_LINE = re.compile(r"^\s*arxiv\s*:\s*\d{4}\.\d{4,5}(?:v\d+)?\b", re.I)


def _title_from_layout(page: "fitz.Page") -> Optional[str]:
    """Title = the largest-font text in the top half of the first page."""
    spans: list[tuple[float, float, str]] = []
    height = page.rect.height
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block["lines"]:
            line_text = " ".join(span["text"].strip() for span in line["spans"])
            if _ARXIV_HEADER_LINE.match(line_text):
                continue
            for span in line["spans"]:
                text = span["text"].strip()
                if len(text) > 1 and span["bbox"][1] < height * 0.5:
                    spans.append((span["size"], span["bbox"][1], text))
    if not spans:
        return None
    biggest = max(s[0] for s in spans)
    parts = [s for s in sorted(spans, key=lambda s: s[1]) if s[0] >= biggest - 0.5]
    title = re.sub(r"\s+", " ", " ".join(p[2] for p in parts)).strip()
    return title if 8 <= len(title) <= 300 else None


_NOT_NAMES = re.compile(
    r"abstract|university|institute|department|school|laboratory|research|google|microsoft|"
    r"facebook|meta|deepmind|openai|college|center|centre|technology|corporation|inc\b|ltd\b",
    re.I,
)
_NAME = re.compile(r"^[A-Z][\w'.\-]+(?:\s+[A-Z][\w'.\-]*\.?){1,3}$")


def _authors_from_layout(page: "fitz.Page", title: Optional[str]) -> list[str]:
    """Strict heuristic: accept the block after the title only if it looks like a list of names."""
    if not title:
        return []
    blocks = [b for b in page.get_text("blocks", sort=True) if b[6] == 0]
    title_key = title[:25].lower()
    for i, b in enumerate(blocks):
        if title_key in _clean_block(b[4]).lower():
            for nxt in blocks[i + 1 : i + 3]:
                raw = nxt[4]
                if "@" in raw or _NOT_NAMES.search(raw):
                    continue
                candidates = [
                    c.strip() for c in re.split(r"\n|,|;|\band\b|\u2217|\*|\d", raw) if c.strip()
                ]
                good = [c for c in candidates if _NAME.match(c)]
                if good and len(good) >= 0.6 * len(candidates):
                    return good
            break
    return []


def _split_meta_authors(raw: str) -> list[str]:
    return [a.strip() for a in re.split(r";|,|\band\b|&", raw) if a.strip()]


_YEAR_LINE = re.compile(
    r"©|copyright|proceedings|published|conference|arxiv|preprint|submitted|accepted|received|journal",
    re.I,
)


def _year_from_text(text: str) -> Optional[str]:
    m = re.search(r"arXiv:(\d{2})(\d{2})\.\d{4,5}", text)
    if m and 1 <= int(m.group(2)) <= 12:
        return str(2000 + int(m.group(1)))
    latest = date.today().year + 1
    years = []
    for line in text.splitlines():
        if _YEAR_LINE.search(line):
            years += [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-3]\d)\b", line) if int(y) <= latest]
    return str(max(years)) if years else None


def _doi_from_text(text: str) -> Optional[str]:
    m = re.search(r"\b(10\.\d{4,9}/[^\s\"<>]+)", text)
    return m.group(1).rstrip(".,;)]}") if m else None


_ARXIV_ID = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5})(?:v\d+)?", re.I)


def _arxiv_id_from_text(text: str) -> Optional[str]:
    m = _ARXIV_ID.search(text)
    return m.group(1) if m else None


_ABSTRACT_HEADING = re.compile(r"^abstract\b[:.\u2014-]*\s*", re.I)
_NEXT_HEADING = re.compile(r"^(1[\s.]|introduction|keywords|index terms|ccs concepts)\b", re.I)


def _abstract_from_pages(pages: list[PageText]) -> Optional[str]:
    """The paragraph that follows an 'Abstract' heading on one of the first two pages."""
    for page in pages[:2]:
        paragraphs = page.text.split("\n\n")
        for i, para in enumerate(paragraphs):
            if not _ABSTRACT_HEADING.match(para.strip()):
                continue
            body = _ABSTRACT_HEADING.sub("", para.strip())
            j = i + 1
            while len(body) < 60 and j < len(paragraphs) and not _NEXT_HEADING.match(paragraphs[j].strip()):
                body = f"{body} {paragraphs[j].strip()}".strip()
                j += 1
            body = re.sub(r"\s+", " ", body).strip()
            if 60 <= len(body) <= 3000:
                return body
    return None


def parse_pdf(path: Path) -> ParsedPdf:
    try:
        doc = fitz.open(path)
    except Exception as exc:  # corrupt / encrypted / not a PDF
        raise ExtractionError(f"Could not open PDF: {exc}") from exc

    with doc:
        if doc.needs_pass:
            raise ExtractionError("This PDF is password-protected and cannot be read.")
        pages: list[PageText] = []
        try:
            for i, page in enumerate(doc, start=1):
                pages.append(PageText(page_number=i, text=_page_text(page)))
        except Exception as exc:
            raise ExtractionError(f"Text extraction failed on page {len(pages) + 1}: {exc}") from exc

        total = sum(len(p.text) for p in pages)
        if total < MIN_TOTAL_CHARS:
            raise ExtractionError(
                "No extractable text found. The PDF looks scanned (images only); "
                "ResearchLens does not perform OCR."
            )

        meta = doc.metadata or {}
        first_page = doc[0]
        title = (meta.get("title") or "").strip()
        if not title or _JUNK_TITLE.search(title) or len(title) < 6:
            title = _title_from_layout(first_page) or ""
        authors = _split_meta_authors(meta.get("author") or "") or _authors_from_layout(first_page, title or None)

        head_text = "\n".join(p.text for p in pages[:2])
        return ParsedPdf(
            pages=pages,
            page_count=len(pages),
            title=title or None,
            authors=authors,
            year=_year_from_text(head_text),
            doi=_doi_from_text(head_text),
            arxiv_id=_arxiv_id_from_text(head_text),
            abstract=_abstract_from_pages(pages),
        )
