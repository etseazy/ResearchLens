"""
Evaluator for ResearchLens retrieval quality.

Runs queries through the retrieval pipeline and measures:
- Recall@K: what fraction of relevant chunks were retrieved
- MRR: rank of first relevant chunk
- NDCG: ranking quality accounting for position
"""

from __future__ import annotations

import json
import os
from typing import Optional

from retrieval.hybrid_retriever import HybridRetriever

from .metrics import EvaluationResults, ndcg_at_k, mean_reciprocal_rank, recall_at_k


class EvalQuery:
    """A single query with ground truth relevant chunks."""
    
    def __init__(self, query_id: str, text: str, relevant_chunk_ids: list[str]):
        self.query_id = query_id
        self.text = text
        self.relevant_chunk_ids = set(relevant_chunk_ids)  # For faster lookup
    
    @staticmethod
    def from_dict(data: dict) -> "EvalQuery":
        """Load from dict (e.g., from JSON)."""
        return EvalQuery(
            query_id=data.get("query_id", data.get("id", "")),
            text=data["query"],
            relevant_chunk_ids=data.get("relevant_chunk_ids", data.get("relevant_chunks", [])),
        )


class EvaluationDataset:
    """Collection of evaluation queries."""
    
    def __init__(self, queries: list[EvalQuery]):
        self.queries = queries
    
    @staticmethod
    def from_json(path: str) -> "EvaluationDataset":
        """
        Load evaluation dataset from JSON.
        
        Expected format:
        [
          {
            "query": "how can we reduce memory cost",
            "relevant_chunk_ids": ["chunk_1", "chunk_2"]
          },
          ...
        ]
        
        Or with explicit IDs:
        [
          {
            "query_id": "q1",
            "query": "...",
            "relevant_chunk_ids": [...]
          },
          ...
        ]
        """
        with open(path) as f:
            data = json.load(f)
        
        # Handle both list and dict-with-queries format
        query_list = data if isinstance(data, list) else data.get("queries", [])
        
        queries = [EvalQuery.from_dict(q) for q in query_list]
        return EvaluationDataset(queries)
    
    def __len__(self) -> int:
        return len(self.queries)


class Evaluator:
    """Evaluates retrieval quality against a ground-truth dataset."""
    
    def __init__(self, index_dir: str | None = None, k_values: list[int] | None = None):
        """
        Initialize evaluator.
        
        Args:
            index_dir: Path to ResearchLens index (from Phase 2)
            k_values: K values for Recall@K and NDCG@K (default: [1, 5, 10])
        """
        self.retriever = HybridRetriever(index_dir)
        self.k_values = k_values or [1, 5, 10]
    
    def evaluate(
        self,
        dataset: EvaluationDataset,
        top_k: int = 20,
        verbose: bool = True,
    ) -> EvaluationResults:
        """
        Evaluate retrieval against ground-truth dataset.
        
        Args:
            dataset: EvaluationDataset with queries and ground truth
            top_k: Number of top results to retrieve for each query
            verbose: Print progress and per-query results
            
        Returns:
            EvaluationResults with per-query and aggregate metrics
        """
        results = EvaluationResults()
        
        for i, query in enumerate(dataset.queries):
            if verbose:
                print(f"[{i+1}/{len(dataset.queries)}] Evaluating: {query.text[:60]}...")
            
            # Retrieve
            retrieved = self.retriever.retrieve(query.text, top_k=top_k)
            ranked_chunk_ids = [r.chunk.chunk_id for r in retrieved]
            
            # Compute metrics
            metrics = {}
            
            # Recall@K for each K
            for k in self.k_values:
                recall_k = recall_at_k(ranked_chunk_ids, query.relevant_chunk_ids, k)
                metrics[f"recall@{k}"] = recall_k
            
            # MRR (across all results)
            mrr = mean_reciprocal_rank(ranked_chunk_ids, query.relevant_chunk_ids)
            metrics["mrr"] = mrr
            
            # NDCG@K for each K
            for k in self.k_values:
                ndcg = ndcg_at_k(ranked_chunk_ids, query.relevant_chunk_ids, k)
                metrics[f"ndcg@{k}"] = ndcg
            
            # Store result
            results.add_query_result(query.query_id, query.text, metrics)
            
            if verbose:
                recall_1 = metrics.get("recall@1", 0)
                recall_5 = metrics.get("recall@5", 0)
                print(f"  → Recall@1={recall_1:.3f}, Recall@5={recall_5:.3f}, MRR={mrr:.3f}")
        
        # Compute aggregates
        metric_names = [
            *[f"recall@{k}" for k in self.k_values],
            "mrr",
            *[f"ndcg@{k}" for k in self.k_values],
        ]
        results.compute_aggregates(metric_names)
        
        if verbose:
            print("\n" + "="*70)
            print("AGGREGATE RESULTS")
            print("="*70)
            for metric, value in sorted(results.metrics.items()):
                if "mean" in metric:
                    std = results.metrics.get(metric.replace("_mean", "_std"), 0)
                    print(f"{metric:20s}: {value:.4f} (±{std:.4f})")
        
        return results
    
    def close(self):
        """Close database connections."""
        self.retriever.close()
