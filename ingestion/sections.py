"""
Section detection.

A heading in an academic PDF is usually distinguishable by some combination of:
  - larger/bolder font than surrounding body text
  - matching (loosely) a known scientific section vocabulary
  - being short (a heading is rarely a full sentence)

We use both signals together rather than either alone, because font-size-only
heuristics misfire on papers with unusual templates, and keyword-only heuristics
miss numbered/custom headings ("4.2 Ablation Study").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .parser import ParsedDocument, Word
from .metadata import _group_words_into_lines

# Canonical section vocabulary -> normalized name. Order doesn't matter; matching is
# by substring/regex against the heading text.
_CANONICAL_SECTIONS = {
    r"^abstract$": "Abstract",
    r"^introduction$": "Introduction",
    r"^related work$|^background$|^literature review$": "Related Work",
    r"^method(ology)?$|^approach$|^model architecture$": "Method",
    r"^experiments?$|^evaluation$|^results?$": "Experiments",
    r"^ablation( study)?$": "Experiments",
    r"^discussion$": "Discussion",
    r"^limitations?$": "Limitations",
    r"^conclusions?$": "Conclusion",
    r"^future work$": "Future Work",
    r"^references?$|^bibliography$": "References",
    r"^appendix$": "Appendix",
    r"^acknowledge?ments?$": "Acknowledgements",
}

_NUMBERED_HEADING_RE = re.compile(r"^\s*(\d+(\.\d+)*)\.?\s+(.*)")


@dataclass
class HeadingCandidate:
    text: str
    page: int
    top: float
    size: float
    is_numbered: bool


def _normalize_section_name(heading_text: str) -> str:
    stripped = heading_text.strip()
    m = _NUMBERED_HEADING_RE.match(stripped)
    body = m.group(3) if m else stripped
    body_lower = body.lower().strip()
    for pattern, canonical in _CANONICAL_SECTIONS.items():
        if re.search(pattern, body_lower):
            return canonical
    # Unrecognized but still a heading (e.g. a custom subsection title) — keep as-is,
    # title-cased, rather than forcing it into a bucket it doesn't belong in.
    return body.strip().title() if body.strip() else "Section"


class SectionDetector:
    def __init__(self, body_font_size: float | None = None):
        self._body_font_size = body_font_size

    def _estimate_body_font_size(self, doc: ParsedDocument) -> float:
        if self._body_font_size is not None:
            return self._body_font_size
        sizes = [w.size for p in doc.pages for w in p.words if w.size]
        if not sizes:
            return 10.0
        sizes.sort()
        return sizes[len(sizes) // 2]  # median ~ body text size

    def _find_heading_candidates(
        self, doc: ParsedDocument, body_size: float
    ) -> list[HeadingCandidate]:
        candidates: list[HeadingCandidate] = []
        for page in doc.pages:
            lines = _group_words_into_lines(page.words)
            for line_words in lines:
                if not line_words:
                    continue
                text = " ".join(w.text for w in line_words).strip()
                # Headings are short lines. A keyword match on a long line is almost
                # always the word appearing inside an ordinary sentence (e.g. "...our
                # method assumes...") rather than an actual heading, so we gate both
                # signals on line length/word count, not just substring presence.
                if not text or len(text) > 80 or len(text.split()) > 8:
                    continue
                avg_size = sum(w.size for w in line_words) / len(line_words)
                is_numbered = bool(_NUMBERED_HEADING_RE.match(text))
                looks_bigger = avg_size >= body_size + 0.8
                # Strip a leading "3." / "3.1" style number before testing against
                # the canonical vocabulary, and anchor the match to the *whole*
                # remaining phrase — this is what keeps an ordinary sentence that
                # merely contains a keyword-like substring ("...future work
                # includes...", "...multi-modal architectures.") from being
                # misread as a heading.
                num_match = _NUMBERED_HEADING_RE.match(text)
                body_text = num_match.group(3).strip() if num_match else text
                keyword_hit = any(
                    re.match(p, body_text.lower().rstrip(".")) for p in _CANONICAL_SECTIONS
                )
                # On page 0, a large/bold line is just as likely to be the title or
                # an author/affiliation line as a real section heading (those get
                # handled separately by MetadataExtractor) — so on page 0 we only
                # trust an explicit keyword or numbered match, not font size alone.
                if page.page_number == 0 and not (is_numbered or keyword_hit):
                    continue
                if is_numbered or looks_bigger or keyword_hit:
                    candidates.append(
                        HeadingCandidate(
                            text=text,
                            page=page.page_number,
                            top=line_words[0].top,
                            size=avg_size,
                            is_numbered=is_numbered,
                        )
                    )
        return candidates

    def detect(self, doc: ParsedDocument) -> list[dict]:
        """
        Returns an ordered list of section boundary dicts:
          {"name": str, "raw_heading": str, "start_page": int, "start_top": float}
        The caller (chunker) turns consecutive boundaries into page/text ranges.

        Only *top-level* headings become section boundaries here. A numbered
        heading like "3.1 Sparse Attention Pattern" is a subsection of "3 Method"
        and is intentionally left for the chunker to pick up — splitting on it here
        would make it indistinguishable from a real top-level section.
        """
        body_size = self._estimate_body_font_size(doc)
        candidates = self._find_heading_candidates(doc, body_size)

        boundaries = []
        for c in candidates:
            m = _NUMBERED_HEADING_RE.match(c.text)
            if m and "." in m.group(1):
                continue  # subsection heading -> not a section boundary
            name = _normalize_section_name(c.text)
            boundaries.append(
                {
                    "name": name,
                    "raw_heading": c.text,
                    "start_page": c.page,
                    "start_top": c.top,
                }
            )

        if not boundaries or boundaries[0]["start_page"] > 0 or boundaries[0]["start_top"] > 50:
            # nothing found before the first real content -> bucket the opening as
            # "Front Matter" so no text is silently dropped from the record
            boundaries.insert(
                0, {"name": "Front Matter", "raw_heading": "", "start_page": 0, "start_top": 0.0}
            )
        return boundaries
