"""Cross-encoder reranking and evidence selection."""
from __future__ import annotations

import math
import threading

from config import Settings
from errors import ModelUnavailableError
from retrieval.bm25 import tokenize


class Reranker:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            name = self._settings.reranker_model
            try:
                from sentence_transformers import CrossEncoder

                self._model = CrossEncoder(name, max_length=512)
            except Exception as exc:
                raise ModelUnavailableError(
                    f"Could not load cross-encoder '{name}': {exc}. "
                    "Check your internet connection for the first download, that "
                    "`sentence-transformers` is installed, and the RERANKER_MODEL setting."
                ) from exc
            return self._model

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def score(self, query: str, passages: list[str]) -> list[float]:
        """Raw relevance logits for (query, passage) pairs. Higher is more relevant."""
        if not passages:
            return []
        import torch

        model = self._load()
        pairs = [(query, p) for p in passages]
        try:  # sentence-transformers >= 5 renamed the argument
            scores = model.predict(pairs, batch_size=16, show_progress_bar=False, activation_fn=torch.nn.Identity())
        except TypeError:
            scores = model.predict(pairs, batch_size=16, show_progress_bar=False, activation_fct=torch.nn.Identity())
        return [float(s) for s in scores]


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(min(x, 50.0), -50.0)))


def _overlap(a: set[str], b: set[str]) -> float:
    """Overlap coefficient: |A ∩ B| / min(|A|, |B|)."""
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def select_evidence(
    scored: list[tuple[object, float]],
    max_items: int,
    min_score: float,
    redundancy_threshold: float = 0.8,
) -> list[tuple[object, float]]:
    """Pick the strongest, non-redundant passages from reranked candidates.

    `scored` holds (chunk, cross-encoder logit) pairs; chunks need `.text`.
    - If even the best passage scores below `min_score`, nothing is returned
      (the caller reports insufficient evidence instead of calling the LLM).
    - Passages that mostly repeat an already selected passage (e.g. overlapping
      neighbouring chunks) are dropped.
    """
    ranked = sorted(scored, key=lambda x: x[1], reverse=True)
    if not ranked or ranked[0][1] < min_score:
        return []
    selected: list[tuple[object, float]] = []
    selected_tokens: list[set[str]] = []
    for chunk, score in ranked:
        if score < min_score:
            break
        tokens = set(tokenize(chunk.text))
        if any(_overlap(tokens, seen) >= redundancy_threshold for seen in selected_tokens):
            continue
        selected.append((chunk, score))
        selected_tokens.append(tokens)
        if len(selected) >= max_items:
            break
    return selected
