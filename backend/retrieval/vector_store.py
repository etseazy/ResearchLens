"""FAISS vector index.

Vector row i corresponds to chunk row i in the paper store. The index is an exact
inner-product index (IndexFlatIP) - at the size of a personal paper library an
exact search is fast and avoids approximate-search tuning.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

import faiss
import numpy as np


class VectorStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.RLock()
        self.index: Optional[faiss.Index] = None
        if path.exists():
            self.index = faiss.read_index(str(path))

    @property
    def ntotal(self) -> int:
        return self.index.ntotal if self.index is not None else 0

    def add(self, vectors: np.ndarray) -> None:
        with self._lock:
            if self.index is None:
                self.index = faiss.IndexFlatIP(vectors.shape[1])
            self.index.add(vectors)

    def reset(self) -> None:
        with self._lock:
            self.index = None

    def save(self) -> None:
        with self._lock:
            if self.index is not None:
                tmp = self.path.with_suffix(".tmp")
                faiss.write_index(self.index, str(tmp))
                tmp.replace(self.path)

    def search(self, query_vec: np.ndarray, k: int, allowed_rows: list[int]) -> list[tuple[int, float]]:
        """Top-k (row, cosine similarity) restricted to `allowed_rows`, best first."""
        with self._lock:
            if self.index is None or self.index.ntotal == 0 or not allowed_rows:
                return []
            k = min(k, len(allowed_rows))
            try:
                params = faiss.SearchParameters()
                params.sel = faiss.IDSelectorBatch(np.asarray(allowed_rows, dtype="int64"))
                scores, ids = self.index.search(query_vec, k, params=params)
                return [(int(i), float(s)) for i, s in zip(ids[0], scores[0]) if i >= 0]
            except Exception:
                # Older FAISS builds without search-time ID selectors: exact search over
                # everything, then filter. Same result, slightly more work.
                scores, ids = self.index.search(query_vec, self.index.ntotal)
                allowed = set(allowed_rows)
                hits = [(int(i), float(s)) for i, s in zip(ids[0], scores[0]) if int(i) in allowed]
                return hits[:k]
