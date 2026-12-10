"""IEEE / APA / MLA citations built only from stored metadata.

Nothing is invented: any missing field is marked as unavailable in the text and
listed in `missing_fields`. Titles are used exactly as stored (no case conversion),
so APA sentence-case titles depend on the stored title's capitalisation.
"""
from __future__ import annotations

import re
from typing import Optional

from models import CitationResponse, Paper


def _split_name(full: str) -> tuple[str, str]:
    """Return (given names, family name). Accepts 'Last, First' or 'First Middle Last'."""
    full = full.strip()
    if "," in full:
        last, first = (p.strip() for p in full.split(",", 1))
        return first, last
    parts = full.split()
    return " ".join(parts[:-1]), parts[-1]


def _initials(given: str) -> str:
    out = []
    for token in given.split():
        pieces = [p for p in token.split("-") if p]
        out.append("-".join(f"{p[0].upper()}." for p in pieces))
    return " ".join(out)


def _join(names: list[str], and_word: str, oxford: bool = True) -> str:
    if len(names) <= 1:
        return "".join(names)
    if len(names) == 2:
        return f"{names[0]} {and_word} {names[1]}"
    return ", ".join(names[:-1]) + (", " if oxford else " ") + f"{and_word} {names[-1]}"


def _doi_url(doi: str) -> str:
    return doi if doi.startswith("http") else f"https://doi.org/{doi}"


def _end(text: str) -> str:
    return text if text.endswith((".", "?", "!")) else text + "."


def _venue(p: Paper) -> str:
    """A preprint's arXiv ID is a legitimate stand-in for a venue, not a guess."""
    if p.venue:
        return p.venue
    if p.arxiv_id:
        return f"arXiv:{p.arxiv_id}"
    return "[Venue unavailable]"


def _identifier(p: Paper) -> Optional[str]:
    """DOI takes priority; an arXiv link is used only when there is no DOI."""
    if p.doi:
        return _doi_url(p.doi)
    if p.arxiv_id:
        return f"https://arxiv.org/abs/{p.arxiv_id}"
    return None


def ieee(p: Paper) -> str:
    names = [f"{_initials(g)} {f}".strip() for g, f in map(_split_name, p.authors)]
    if not names:
        authors = "[Authors unavailable]"
    elif len(names) > 6:
        authors = f"{names[0]} et al."
    else:
        authors = _join(names, "and")
    year = p.year or "[Year unavailable]"
    text = f'{authors}, "{p.title}," {_venue(p)}, {year}'
    ident = _identifier(p)
    return text + (f", {ident}." if ident else ".")


def apa(p: Paper) -> str:
    names = [f"{f}, {_initials(g)}".strip().rstrip(",") for g, f in map(_split_name, p.authors[:20])]
    if not names:
        authors = "[Authors unavailable]"
    elif len(names) == 1:
        authors = names[0]
    else:  # APA 7 always puts a comma before the ampersand
        authors = ", ".join(names[:-1]) + ", & " + names[-1]
    year = p.year or "Year unavailable"
    parts = [f"{_end(authors)} ({year}). {_end(p.title)}", _end(_venue(p))]
    ident = _identifier(p)
    if ident:
        parts.append(ident)
    return " ".join(parts)


def mla(p: Paper) -> str:
    people = [_split_name(a) for a in p.authors]
    if not people:
        authors = "[Authors unavailable]"
    else:
        first = f"{people[0][1]}, {people[0][0]}".strip().rstrip(",")
        if len(people) == 1:
            authors = first
        elif len(people) == 2:
            authors = f"{first}, and {people[1][0]} {people[1][1]}".replace("  ", " ")
        else:
            authors = f"{first}, et al"
    year = p.year or "[Year unavailable]"
    text = f'{_end(authors)} "{_end(p.title)}" {_venue(p)}, {year}'
    ident = _identifier(p)
    return text + (f", {ident}." if ident else ".")


class CitationService:
    def build(self, paper: Paper) -> CitationResponse:
        missing = []
        if not paper.authors:
            missing.append("authors")
        if not paper.year:
            missing.append("year")
        if not paper.venue and not paper.arxiv_id:
            missing.append("venue (journal or conference)")
        if not paper.doi and not paper.arxiv_id:
            missing.append("DOI")
        return CitationResponse(
            paper_id=paper.id,
            ieee=re.sub(r"\s+", " ", ieee(paper)),
            apa=re.sub(r"\s+", " ", apa(paper)),
            mla=re.sub(r"\s+", " ", mla(paper)),
            missing_fields=missing,
        )
