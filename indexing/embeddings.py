"""
Embedding model — the "dense retrieval" half of the knowledge store.

The interface (`EmbeddingModel`) is what matters architecturally: `fit`, `embed`,
`embed_query`, `dim`. Anything implementing those four can be dropped into the
vector store below with no other code changing.

`TfidfSvdEmbedder` is the concrete implementation shipped here. It's Latent
Semantic Analysis — TF-IDF followed by truncated SVD — not a neural embedding
model, so it's a genuine but weaker semantic signal than something like a
sentence-transformer: it captures co-occurrence-based topic similarity well, but
won't do deeper paraphrase-level matching ("reduces compute cost" vs "improves
efficiency") as reliably as a trained encoder.

It exists because this sandbox has no network access to download model weights.
The moment a real embedding model (sentence-transformers, an API embedding
endpoint, etc.) is reachable, drop in a second class implementing the same
interface and point `build_index.py` at it — nothing else in Phase 2 or later
phases needs to change, because they only ever talk to the `EmbeddingModel`
interface, never to TF-IDF/SVD specifics.
"""

from __future__ import annotations

import pickle
from abc import ABC, abstractmethod

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize


class EmbeddingModel(ABC):
    @abstractmethod
    def fit(self, texts: list[str]) -> None: ...

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed([text])[0]

    @property
    @abstractmethod
    def dim(self) -> int: ...

    def save(self, path: str) -> None:
        with open(path, "wb") as f:
            pickle.dump(self, f)

    @staticmethod
    def load(path: str) -> "EmbeddingModel":
        with open(path, "rb") as f:
            return pickle.load(f)


class TfidfSvdEmbedder(EmbeddingModel):
    """Local, dependency-free stand-in dense embedder (TF-IDF -> truncated SVD -> L2 norm)."""

    def __init__(self, n_components: int = 128, max_features: int = 20000):
        self.n_components = n_components
        self.max_features = max_features
        self.vectorizer = TfidfVectorizer(
            max_features=max_features,
            stop_words="english",
            ngram_range=(1, 2),
            min_df=1,
        )
        self.svd: TruncatedSVD | None = None
        self._dim = None

    def fit(self, texts: list[str]) -> None:
        tfidf = self.vectorizer.fit_transform(texts)
        n_components = min(self.n_components, tfidf.shape[0] - 1, tfidf.shape[1] - 1)
        n_components = max(n_components, 2)
        self.svd = TruncatedSVD(n_components=n_components, random_state=42)
        self.svd.fit(tfidf)
        self._dim = n_components

    def embed(self, texts: list[str]) -> np.ndarray:
        if self.svd is None:
            raise RuntimeError("Embedder must be fit() before embed()")
        tfidf = self.vectorizer.transform(texts)
        reduced = self.svd.transform(tfidf)
        return normalize(reduced)  # L2-normalize so dot product == cosine similarity

    @property
    def dim(self) -> int:
        if self._dim is None:
            raise RuntimeError("Embedder must be fit() before dim is known")
        return self._dim
