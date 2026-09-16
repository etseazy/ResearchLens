"""
Evaluation framework for ResearchLens.

Metrics and tools for benchmarking retrieval/ranking quality.
"""

from .evaluator import Evaluator, EvaluationDataset, EvalQuery
from .metrics import EvaluationResults, recall_at_k, mean_reciprocal_rank, ndcg_at_k

__all__ = [
    "Evaluator",
    "EvaluationDataset",
    "EvalQuery",
    "EvaluationResults",
    "recall_at_k",
    "mean_reciprocal_rank",
    "ndcg_at_k",
]
