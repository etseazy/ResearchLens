"""
Cross-Encoder reranking — scoring (query, passage) pairs jointly for relevance.

The interface (`Reranker.score(query, passage) -> float`) is what matters
architecturally. This is now implemented with a real neural Cross-Encoder model:
`cross-encoder/ms-marco-MiniLMv2-L-12`, which is purpose-built for relevance
ranking and trained on the MS MARCO dataset.

Unlike embedding-based scoring which compares independently-built vectors,
a Cross-Encoder jointly encodes the query and passage, allowing it to:
- Attend across both simultaneously
- Capture query-specific relevance cues in the passage
- Score the pair directly (0-1 relevance probability)

The model is loaded lazily on first use and cached locally.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

import numpy as np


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


class CrossEncoderReranker(Reranker):
    """
    Real neural Cross-Encoder reranker using cross-encoder/ms-marco-MiniLMv2-L-12.
    
    Scores (query, passage) pairs jointly for relevance. Model is loaded lazily
    on first call and cached for efficiency.
    """

    MODEL_NAME = "cross-encoder/ms-marco-MiniLMv2-L-12"

    def __init__(self):
        self.model = None  # Lazy-loaded on first score() call

    def _ensure_model_loaded(self) -> None:
        """Load the model from sentence-transformers if not already loaded."""
        if self.model is not None:
            return

        try:
            from sentence_transformers import CrossEncoder
        except ImportError:
            raise ImportError(
                "sentence-transformers is required for neural cross-encoder reranking. "
                "Install it with: pip install sentence-transformers"
            )

        try:
            self.model = CrossEncoder(self.MODEL_NAME)
        except Exception as e:
            raise RuntimeError(
                f"Failed to load Cross-Encoder model {self.MODEL_NAME}. "
                f"Ensure you have internet access to download from Hugging Face. Error: {e}"
            ) from e

    def score(self, query: str, passage: str) -> float:
        """
        Score the relevance of a passage to a query (0-1).
        
        Uses a neural Cross-Encoder that jointly encodes the query and passage.
        
        Args:
            query: The search query
            passage: The candidate passage to score
            
        Returns:
            Relevance score (0-1, higher is more relevant)
        """
        if not query.strip() or not passage.strip():
            return 0.0

        self._ensure_model_loaded()
        
        # CrossEncoder.predict returns logits; apply sigmoid to map to 0-1
        scores = self.model.predict([[query, passage]])
        
        # Apply sigmoid to map to 0-1 range
        score = float(1 / (1 + np.exp(-scores[0])))
        return score
