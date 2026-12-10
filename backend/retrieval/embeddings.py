"""Local sentence-transformers embeddings (L2-normalised, so inner product == cosine)."""
from __future__ import annotations

import threading

import numpy as np

from config import Settings
from errors import ModelUnavailableError


class Embedder:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            name = self._settings.embedding_model
            try:
                from sentence_transformers import SentenceTransformer

                model = SentenceTransformer(name)
                model.max_seq_length = self._settings.embedding_max_seq_length
            except Exception as exc:
                raise ModelUnavailableError(
                    f"Could not load embedding model '{name}': {exc}. "
                    "Check your internet connection for the first download, that "
                    "`sentence-transformers` is installed, and the EMBEDDING_MODEL setting."
                ) from exc
            self._model = model
            return model

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        model = self._load()
        vectors = model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return np.ascontiguousarray(vectors, dtype="float32")

    def encode_query(self, query: str) -> np.ndarray:
        return self.encode([query])
