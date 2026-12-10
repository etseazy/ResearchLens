"""BM25 lexical retrieval over the same chunks as the vector index.

Academic text is full of exact tokens (model names, datasets, abbreviations) that
embeddings blur together, so lexical matching complements semantic search.
Row i here is chunk row i in the paper store, identical to the FAISS rows.
"""
from __future__ import annotations

import pickle
import re
import threading
from pathlib import Path
from typing import Optional

import numpy as np
from rank_bm25 import BM25Okapi

_STOPWORDS = frozenset(
    "a an and are as at be been but by can did do does for from had has have how in into is it its "
    "of on or that the their there these this those to was were what when where which who whom why "
    "will with would you your we our paper papers".split()
)
_TOKEN = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens. Compound terms like 'all-minilm-l6-v2' are kept whole *and* split."""
    tokens: list[str] = []
    for tok in _TOKEN.findall(text.lower()):
        parts = re.split(r"[-_.]", tok)
        if len(parts) > 1:
            tokens.append(tok)
        tokens.extend(p for p in parts if p and p not in _STOPWORDS)
    return tokens


class BM25Index:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self.tokens: list[list[str]] = []
        self._bm25: Optional[BM25Okapi] = None
        if path.exists():
            with path.open("rb") as f:
                self.tokens = pickle.load(f)["tokens"]
            self._rebuild()

    @property
    def size(self) -> int:
        return len(self.tokens)

    def _rebuild(self) -> None:
        self._bm25 = BM25Okapi(self.tokens) if self.tokens else None

    def add(self, texts: list[str]) -> None:
        with self._lock:
            self.tokens.extend(tokenize(t) for t in texts)
            self._rebuild()

    def reset(self) -> None:
        with self._lock:
            self.tokens = []
            self._bm25 = None

    def save(self) -> None:
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            with tmp.open("wb") as f:
                pickle.dump({"tokens": self.tokens}, f)
            tmp.replace(self.path)

    def search(self, query: str, k: int, allowed_rows: list[int]) -> list[tuple[int, float]]:
        with self._lock:
            q = tokenize(query)
            if self._bm25 is None or not q or not allowed_rows:
                return []
            scores = self._bm25.get_scores(q)
            rows = np.asarray(allowed_rows)
            sub = scores[rows]
            order = np.argsort(-sub)[:k]
            return [(int(rows[i]), float(sub[i])) for i in order if sub[i] > 0]
