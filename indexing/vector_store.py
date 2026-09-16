"""
VectorStore — flat, in-memory (numpy) vector index with cosine similarity search.

This is the local stand-in for pgvector/Qdrant. The interface (`add`, `search`,
`save`, `load`) is what any later swap needs to preserve — at collection sizes in
the tens of thousands of chunks, brute-force cosine similarity via numpy is
genuinely fast enough that this isn't just a toy; it only stops being the right
choice once a collection grows past what comfortably fits in memory, which is
exactly the point at which swapping in pgvector/Qdrant behind the same interface
becomes worth it.
"""

from __future__ import annotations

import json
import os

import numpy as np


class VectorStore:
    def __init__(self):
        self.ids: list[str] = []
        self.vectors: np.ndarray | None = None  # shape (n, dim), L2-normalized

    def build(self, ids: list[str], vectors: np.ndarray) -> None:
        assert len(ids) == vectors.shape[0]
        self.ids = ids
        self.vectors = vectors

    def search(self, query_vector: np.ndarray, top_k: int = 10) -> list[tuple[str, float]]:
        if self.vectors is None or len(self.ids) == 0:
            return []
        # vectors are pre-normalized (see embeddings.py), so dot product == cosine similarity
        scores = self.vectors @ query_vector
        top_idx = np.argsort(-scores)[:top_k]
        return [(self.ids[i], float(scores[i])) for i in top_idx]

    def save(self, dir_path: str) -> None:
        os.makedirs(dir_path, exist_ok=True)
        np.save(os.path.join(dir_path, "vectors.npy"), self.vectors)
        with open(os.path.join(dir_path, "ids.json"), "w") as f:
            json.dump(self.ids, f)

    @classmethod
    def load(cls, dir_path: str) -> "VectorStore":
        store = cls()
        store.vectors = np.load(os.path.join(dir_path, "vectors.npy"))
        with open(os.path.join(dir_path, "ids.json")) as f:
            store.ids = json.load(f)
        return store
