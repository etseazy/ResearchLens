"""
Structure-aware chunking.

This is the module that most distinguishes this system from naive RAG. Instead of
splitting every N tokens with no regard for structure, we:

  1. Only ever chunk *within* a detected section (a chunk never straddles, say,
     Method and Experiments).
  2. Split at paragraph boundaries (detected from vertical whitespace between lines),
     not at arbitrary token counts.
  3. Track lightweight subsection headings (numbered sub-headings like "3.1 ...")
     within a section so a chunk knows not just "Experiments" but, where available,
     "Experiments > Ablation Study".
  4. Tag every chunk with paper_id, section, subsection, page, and its order within
     the section — everything downstream retrieval/citation needs, with nothing to
     re-derive later.

This is a heuristic, layout-based implementation appropriate for phase 1. It is
intentionally isolated behind this one module so a future upgrade (e.g. a learned
layout model) only has to change this file, not anything downstream.
"""

from __future__ import annotations

from .metadata import _group_words_into_lines
from .models import Chunk, Section, make_id
from .parser import ParsedDocument
from .sections import _NUMBERED_HEADING_RE

_PARAGRAPH_GAP_RATIO = 1.6  # gap > this * median line height => new paragraph
_MAX_SUBSECTION_WORDS = 12


def _is_subsection_heading(text: str) -> bool:
    m = _NUMBERED_HEADING_RE.match(text)
    if not m:
        return False
    number = m.group(1)
    if "." not in number:
        return False  # top-level numbered heading, already consumed as a section
    return len(text.split()) <= _MAX_SUBSECTION_WORDS


def _median_line_height(doc: ParsedDocument) -> float:
    gaps = []
    for page in doc.pages:
        lines = _group_words_into_lines(page.words)
        for a, b in zip(lines, lines[1:]):
            gap = b[0].top - a[0].top
            if 0 < gap < 40:
                gaps.append(gap)
    if not gaps:
        return 12.0
    gaps.sort()
    return gaps[len(gaps) // 2]


class StructureAwareChunker:
    def build_sections(self, doc: ParsedDocument, boundaries: list[dict], paper_id: str) -> list[Section]:
        line_height = _median_line_height(doc)
        sections: list[Section] = []

        for i, b in enumerate(boundaries):
            start_page, start_top = b["start_page"], b["start_top"]
            if i + 1 < len(boundaries):
                end_page, end_top = boundaries[i + 1]["start_page"], boundaries[i + 1]["start_top"]
            else:
                end_page, end_top = doc.num_pages, 0.0  # to the end of the document

            lines_in_range = []
            for page in doc.pages:
                if page.page_number < start_page or page.page_number > end_page:
                    continue
                for line_words in _group_words_into_lines(page.words):
                    top = line_words[0].top
                    if page.page_number == start_page and top < start_top:
                        continue
                    if page.page_number == end_page and (top >= end_top and end_page != doc.num_pages):
                        continue
                    if page.page_number == end_page and end_page == doc.num_pages and end_top == 0.0 and i + 1 < len(boundaries):
                        continue
                    lines_in_range.append((page.page_number, line_words))

            # drop the heading line itself (first line, if it matches the raw heading)
            if lines_in_range and b["raw_heading"]:
                first_text = " ".join(w.text for w in lines_in_range[0][1]).strip()
                if first_text == b["raw_heading"].strip():
                    lines_in_range = lines_in_range[1:]

            section = Section(
                name=b["name"],
                raw_heading=b["raw_heading"],
                start_page=start_page,
                end_page=end_page,
            )

            current_subsection = None
            paragraph_lines: list[tuple[int, list]] = []
            order = 0

            def flush_paragraph():
                nonlocal order
                if not paragraph_lines:
                    return
                text = " ".join(
                    " ".join(w.text for w in lw) for _, lw in paragraph_lines
                ).strip()
                if text:
                    page_no = paragraph_lines[0][0]
                    chunk = Chunk(
                        chunk_id=make_id(paper_id, section.name, str(page_no), str(order)),
                        paper_id=paper_id,
                        section=section.name,
                        subsection=current_subsection,
                        page=page_no,
                        order=order,
                        chunk_type="paragraph",
                        text=text,
                    )
                    section.chunks.append(chunk)
                    order += 1
                paragraph_lines.clear()

            prev_top = None
            prev_page = None
            for page_no, line_words in lines_in_range:
                text = " ".join(w.text for w in line_words).strip()
                if not text:
                    continue

                if _is_subsection_heading(text):
                    flush_paragraph()
                    m = _NUMBERED_HEADING_RE.match(text)
                    current_subsection = m.group(3).strip() if m else text
                    prev_top, prev_page = None, page_no
                    continue

                top = line_words[0].top
                new_paragraph = (
                    prev_top is None
                    or prev_page != page_no
                    or (top - prev_top) > _PARAGRAPH_GAP_RATIO * line_height
                )
                if new_paragraph and paragraph_lines:
                    flush_paragraph()

                paragraph_lines.append((page_no, line_words))
                prev_top, prev_page = top, page_no

            flush_paragraph()
            sections.append(section)

        return sections
