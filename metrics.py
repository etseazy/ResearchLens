"""
Core evaluation metrics for information retrieval.

Metrics for evaluating ranking quality:
- Recall@K: fraction of relevant items appearing in top-K results
- MRR: Mean Reciprocal Rank, average 1/rank of first relevant item
- NDCG: Normalized Discounted Cumulative Gain (relevance-weighted, position-discounted)
"""

from __future__ import annotations

import math
from typing import Optional


def recall_at_k(ranked_items: list[str], relevant_items: set[str], k: int) -> float:
    """
    Recall@K: fraction of relevant items in top-K results.
    
    Args:
        ranked_items: List of item IDs in rank order (best first)
        relevant_items: Set of item IDs that are relevant
        k: Number of top results to consider
        
    Returns:
        Recall@K (0-1). If no relevant items exist, returns 0.
    """
    if not relevant_items:
        return 0.0
    
    top_k = ranked_items[:k]
    hits = len(set(top_k) & relevant_items)
    return hits / len(relevant_items)


def mean_reciprocal_rank(ranked_items: list[str], relevant_items: set[str]) -> float:
    """
    MRR: Mean Reciprocal Rank.
    
    1 / rank of the first relevant item. Returns 0 if no relevant item in results.
    
    Args:
        ranked_items: List of item IDs in rank order (best first)
        relevant_items: Set of item IDs that are relevant
        
    Returns:
        MRR (0-1). 0 if no relevant item found.
    """
    for rank, item in enumerate(ranked_items, start=1):
        if item in relevant_items:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(
    ranked_items: list[str],
    relevant_items: set[str],
    k: int,
    relevance_scores: Optional[dict[str, float]] = None,
) -> float:
    """
    NDCG@K: Normalized Discounted Cumulative Gain.
    
    Measures ranking quality accounting for both correctness and position.
    - Items at higher ranks contribute more
    - Relevant items get higher gain (or custom gain from relevance_scores)
    - Normalized by the best possible ranking (all relevant items at top)
    
    Args:
        ranked_items: List of item IDs in rank order (best first)
        relevant_items: Set of item IDs that are relevant
        k: Number of top results to consider
        relevance_scores: Optional dict mapping item_id -> relevance (0-1).
                         If not provided, relevant items get gain 1.0, others 0.0
        
    Returns:
        NDCG@K (0-1). 0 if no relevant items.
    """
    if not relevant_items:
        return 0.0
    
    # Default: binary relevance (relevant=1, not relevant=0)
    if relevance_scores is None:
        relevance_scores = {item: 1.0 for item in relevant_items}
    
    # Calculate DCG@K
    dcg = 0.0
    for rank, item in enumerate(ranked_items[:k], start=1):
        gain = relevance_scores.get(item, 0.0)
        # Standard log2 discount: 1/log2(rank+1)
        discount = 1.0 / math.log2(rank + 1)
        dcg += gain * discount
    
    # Calculate IDCG@K: best possible DCG (all relevant items at top, sorted by relevance)
    idcg = 0.0
    # Sort relevant items by relevance descending
    sorted_gains = sorted(
        [relevance_scores.get(item, 0.0) for item in relevant_items],
        reverse=True
    )
    # Apply discount
    for rank, gain in enumerate(sorted_gains[:k], start=1):
        discount = 1.0 / math.log2(rank + 1)
        idcg += gain * discount
    
    # Normalize
    if idcg == 0.0:
        return 0.0
    return dcg / idcg


class EvaluationResults:
    """Container for per-query and aggregate evaluation metrics."""
    
    def __init__(self):
        self.per_query = []  # list of dicts: {query, recall_1, recall_5, mrr, ndcg_5, ...}
        self.metrics = {}  # aggregate metrics
    
    def add_query_result(self, query_id: str, query_text: str, metrics_dict: dict):
        """Add a single query's evaluation result."""
        entry = {"query_id": query_id, "query_text": query_text}
        entry.update(metrics_dict)
        self.per_query.append(entry)
    
    def compute_aggregates(self, metric_names: list[str]) -> None:
        """Compute mean and std for specified metrics across all queries."""
        for metric in metric_names:
            values = [q[metric] for q in self.per_query if metric in q]
            if values:
                mean = sum(values) / len(values)
                self.metrics[f"{metric}_mean"] = mean
                
                # Compute std dev
                variance = sum((v - mean) ** 2 for v in values) / len(values)
                std = math.sqrt(variance)
                self.metrics[f"{metric}_std"] = std
                self.metrics[f"{metric}_count"] = len(values)
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "per_query": self.per_query,
            "aggregate": self.metrics,
        }
