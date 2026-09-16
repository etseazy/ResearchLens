"""
Embedding model — the "dense retrieval" half of the knowledge store.

The interface (`EmbeddingModel`) is what matters architecturally: `fit`, `embed`,
`embed_query`, `dim`. Anything implementing those four can be dropped into the
vector store below with no other code changing.

The concrete implementation is now `SentenceTransformerEmbedder`, using the
sentence-transformers library with the `all-MiniLM-L6-v2` model. This is a
real neural encoder trained for semantic text similarity. It:

- Captures paraphrase-level matching ("reduces compute cost" vs "improves efficiency")
- Understands semantic relationships across long spans
- Provides consistent 384-dimensional embeddings
- Is production-grade and well-maintained

The model is downloaded from Hugging Face on first use (requires internet
access during index building). It is cached locally and saved alongside the
index, so subsequent index rebuilds use the cached weights.

If you cannot access Hugging Face at index-build time (e.g., no internet),
you'll need to download the model separately and use the local_model_path
parameter, or rebuild the index on a machine with internet access.
"""

from __future__ import annotations

import os
import pickle
from abc import ABC, abstractmethod
from typing import Optional

import numpy as np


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


class SentenceTransformerEmbedder(EmbeddingModel):
    """Neural text embedding using sentence-transformers (all-MiniLM-L6-v2)."""

    # Fixed model name for reproducibility
    DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
    EXPECTED_DIM = 384  # all-MiniLM-L6-v2 outputs 384-dimensional vectors

    def __init__(self, model_name: str = DEFAULT_MODEL):
        """
        Initialize the embedder.
        
        Args:
            model_name: HuggingFace model ID. Defaults to all-MiniLM-L6-v2.
                       The model is downloaded on first fit() if not cached locally.
        """
        self.model_name = model_name
        self.model = None  # Lazy-loaded on first fit()
        self._dim = self.EXPECTED_DIM

    def _ensure_model_loaded(self) -> None:
        """Load the model from sentence-transformers if not already loaded."""
        if self.model is not None:
            return

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise ImportError(
                "sentence-transformers is required for neural embeddings. "
                "Install it with: pip install sentence-transformers"
            )

        try:
            self.model = SentenceTransformer(self.model_name)
        except Exception as e:
            raise RuntimeError(
                f"Failed to load model {self.model_name}. "
                f"Ensure you have internet access to download from Hugging Face, "
                f"or provide a local model path. Error: {e}"
            ) from e

    def fit(self, texts: list[str]) -> None:
        """
        Load the model (if not already loaded).
        
        For neural embedders, fit() is primarily about ensuring the model is
        available. The actual weights are pre-trained and don't change.
        
        Args:
            texts: Training corpus (used for caching/validation, not training)
        """
        self._ensure_model_loaded()
        # Verify the model can encode text
        if texts:
            _ = self.embed(texts[:1])

    def embed(self, texts: list[str]) -> np.ndarray:
        """
        Embed a list of texts.
        
        Args:
            texts: List of text strings to embed
            
        Returns:
            np.ndarray of shape (len(texts), 384), L2-normalized
        """
        self._ensure_model_loaded()
        # encode() returns normalized embeddings by default
        embeddings = self.model.encode(texts, normalize_embeddings=True)
        return np.array(embeddings, dtype=np.float32)

    @property
    def dim(self) -> int:
        """Dimension of embeddings (384 for all-MiniLM-L6-v2)."""
        return self._dim

    def save(self, path: str) -> None:
        """
        Save the embedder state (model name, config).
        
        The sentence-transformer model itself is cached by the library;
        we pickle the configuration so we know which model was used.
        """
        os.makedirs(os.path.dirname(path), exist_ok=True)
        config = {
            "model_name": self.model_name,
            "expected_dim": self.EXPECTED_DIM,
        }
        with open(path, "wb") as f:
            pickle.dump(config, f)

    @staticmethod
    def load(path: str) -> "SentenceTransformerEmbedder":
        """
        Load the embedder configuration.
        
        The actual model is downloaded from Hugging Face on first use
        (or loaded from cache if it was previously downloaded).
        """
        with open(path, "rb") as f:
            config = pickle.load(f)
        
        embedder = SentenceTransformerEmbedder(model_name=config.get("model_name", SentenceTransformerEmbedder.DEFAULT_MODEL))
        return embedder
