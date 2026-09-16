"""
BM25Index — lexical retrieval via Okapi BM25.

Implemented directly rather than depending on the `rank-bm25` package (listed in
requirements.txt for when PyPI is reachable) because the algorithm is small,
well-specified, and this way there's no dependency risk for something this central
to the retrieval pipeline. `rank-bm25`'s `BM25Okapi` is a drop-in replacement if
preferred later — same formula, same inputs/outputs.

This exists specifically to catch what dense/semantic retrieval misses: exact
terms, acronyms, model names, hyperparameter values ("LoRA rank 8") — matches that
depend on the literal token being present, not just topical similarity.
"""

from __future__ import annotations

import math
import pickle
import re
from collections import Counter, defaultdict

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class BM25Index:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.ids: list[str] = []
        self.doc_freqs: list[Counter] = []      # per-doc term counts
        self.doc_lengths: list[int] = []
        self.avg_doc_length: float = 0.0
        self.df: dict[str, int] = defaultdict(int)   # term -> number of docs containing it
        self.idf: dict[str, float] = {}
        self.n_docs = 0

    def build(self, ids: list[str], texts: list[str]) -> None:
        assert len(ids) == len(texts)
        self.ids = ids
        self.n_docs = len(texts)
        self.doc_freqs = []
        self.doc_lengths = []
        self.df = defaultdict(int)

        for text in texts:
            tokens = tokenize(text)
            counts = Counter(tokens)
            self.doc_freqs.append(counts)
            self.doc_lengths.append(len(tokens))
            for term in counts:
                self.df[term] += 1

        self.avg_doc_length = (
            sum(self.doc_lengths) / self.n_docs if self.n_docs else 0.0
        )

        # standard Okapi BM25 idf, floored at a small epsilon to avoid negative
        # weights for terms that appear in more than half the corpus
        self.idf = {}
        for term, df in self.df.items():
            idf = math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0)
            self.idf[term] = idf

    def _score(self, query_tokens: list[str], doc_idx: int) -> float:
        score = 0.0
        counts = self.doc_freqs[doc_idx]
        dl = self.doc_lengths[doc_idx]
        for term in query_tokens:
            if term not in counts:
                continue
            f = counts[term]
            idf = self.idf.get(term, 0.0)
            denom = f + self.k1 * (1 - self.b + self.b * dl / (self.avg_doc_length or 1))
            score += idf * (f * (self.k1 + 1)) / denom
        return score

    def search(self, query: str, top_k: int = 10) -> list[tuple[str, float]]:
        query_tokens = tokenize(query)
        if not query_tokens or self.n_docs == 0:
            return []
        scores = [
            (self.ids[i], self._score(query_tokens, i)) for i in range(self.n_docs)
        ]
        scores.sort(key=lambda x: -x[1])
        return [s for s in scores[:top_k] if s[1] > 0]

    def save(self, path: str) -> None:
        with open(path, "wb") as f:
            pickle.dump(self, f)

    @classmethod
    def load(cls, path: str) -> "BM25Index":
        with open(path, "rb") as f:
            return pickle.load(f)
