#!/usr/bin/env python3
"""
Benchmark ResearchLens retrieval quality against an evaluation dataset.

Usage:
    python eval_benchmark.py path/to/eval_dataset.json [--output results.json] [--top-k 20]
"""

import argparse
import json
import sys
from pathlib import Path

from evaluation.evaluator import Evaluator, EvaluationDataset


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark ResearchLens retrieval quality"
    )
    parser.add_argument(
        "dataset_path",
        help="Path to evaluation dataset JSON file",
    )
    parser.add_argument(
        "--index-dir",
        default=None,
        help="Path to ResearchLens index directory (default: indexing/output)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Save results to JSON file (default: don't save)",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=20,
        help="Number of top results to retrieve (default: 20)",
    )
    parser.add_argument(
        "--k-values",
        type=int,
        nargs="+",
        default=[1, 5, 10],
        help="K values for Recall@K and NDCG@K (default: 1 5 10)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress verbose output",
    )
    
    args = parser.parse_args()
    
    # Verify dataset exists
    dataset_path = Path(args.dataset_path)
    if not dataset_path.exists():
        print(f"Error: Dataset file not found: {dataset_path}", file=sys.stderr)
        return 1
    
    # Load dataset
    try:
        print(f"Loading evaluation dataset: {dataset_path}")
        dataset = EvaluationDataset.from_json(str(dataset_path))
        print(f"Loaded {len(dataset)} queries")
    except Exception as e:
        print(f"Error loading dataset: {e}", file=sys.stderr)
        return 1
    
    # Initialize evaluator
    try:
        evaluator = Evaluator(index_dir=args.index_dir, k_values=args.k_values)
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        print("Run `python run_phase2.py build` to build the index first.", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error initializing evaluator: {e}", file=sys.stderr)
        return 1
    
    # Run evaluation
    try:
        results = evaluator.evaluate(
            dataset,
            top_k=args.top_k,
            verbose=not args.quiet,
        )
    except Exception as e:
        print(f"Error during evaluation: {e}", file=sys.stderr)
        return 1
    finally:
        evaluator.close()
    
    # Save results if requested
    if args.output:
        try:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w") as f:
                json.dump(results.to_dict(), f, indent=2)
            print(f"\nResults saved to: {output_path}")
        except Exception as e:
            print(f"Error saving results: {e}", file=sys.stderr)
            return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
