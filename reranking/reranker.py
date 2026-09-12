"""
Cross-encoder-style reranking.

A real cross-encoder jointly encodes (query, passage) pairs and scores relevance
directly — more accurate than embedding similarity because it can attend across
the query and passage together instead of comparing two independently-built
vectors. This sandbox has no network access to download a trained cross-encoder's
weights, so `LexicalOverlapReranker` is a heuristic stand-in that approximates
the same idea with a score computed fresh *per (query, passage) pair*:
IDF-weighted term overlap, an exact-phrase bonus, and a length penalty.

The interface (`Reranker.score`) is what matters architecturally. Swap in a real
cross-encoder (e.g. sentence-transformers' `CrossEncoder` with a trained
ms-marco/BGE reranker checkpoint) later by implementing `score()`  — nothing
above this layer (evidence selection, reasoning, verification) needs to change.
"""

from __future__ import annotations

import math
import re
from abc import ABC, abstractmethod
from collections import Counter

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class Reranker(ABC):
    @abstractmethod
    def score(self, query: str, passage: str) -> float: ...

    def rerank(self, query: str, items: list) -> list[tuple]:
        """items: anything with a `.chunk.text` attribute (RetrievalResult) or
        plain text; returns [(item, score), ...] sorted best first."""
        scored = []
        for item in items:
            text = item.chunk.text if hasattr(item, "chunk") else str(item)
            scored.append((item, self.score(query, text)))
        scored.sort(key=lambda x: -x[1])
        return scored


class LexicalOverlapReranker(Reranker):
    """
    Heuristic (query, passage) relevance scorer:
      - IDF-weighted term overlap: rarer shared terms count for more
      - term coverage: fraction of unique query terms present in the passage
      - exact phrase bonus: reward the passage containing a multi-word query
        substring verbatim, which single-vector embedding similarity can miss
      - length penalty: mildly discounts very long passages so coverage isn't free
    """

    def __init__(self, corpus_texts: list[str] | None = None):
        self.doc_freq: Counter = Counter()
        self.n_docs = 0
        if corpus_texts:
            self.fit(corpus_texts)

    def fit(self, corpus_texts: list[str]) -> None:
        self.n_docs = len(corpus_texts)
        self.doc_freq = Counter()
        for text in corpus_texts:
            for term in set(_tokenize(text)):
                self.doc_freq[term] += 1

    def _idf(self, term: str) -> float:
        if not self.n_docs:
            return 1.0
        df = self.doc_freq.get(term, 0)
        return math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0)

    def score(self, query: str, passage: str) -> float:
        q_tokens = _tokenize(query)
        p_tokens = _tokenize(passage)
        if not q_tokens or not p_tokens:
            return 0.0

        p_counts = Counter(p_tokens)
        q_unique = set(q_tokens)

        weighted_overlap = 0.0
        matched = 0
        for term in q_unique:
            if term in p_counts:
                matched += 1
                weighted_overlap += self._idf(term) * min(p_counts[term], 3)
        coverage = matched / len(q_unique)

        phrase_bonus = 0.0
        q_words = query.lower().split()
        p_lower = passage.lower()
        for n in range(min(5, len(q_words)), 1, -1):
            found = False
            for i in range(len(q_words) - n + 1):
                phrase = " ".join(q_words[i : i + n])
                if phrase in p_lower:
                    phrase_bonus = n * 0.5
                    found = True
                    break
            if found:
                break

        length_penalty = 1.0 / (1.0 + math.log(1 + len(p_tokens) / 50.0))
        return (weighted_overlap * coverage + phrase_bonus) * length_penalty
