#!/usr/bin/env python3
"""
CLI entry point for Phase 3: Hybrid Retrieval (dense + BM25 fused via RRF).

Usage:
    python run_phase3.py query "your question here" [--top-k N]

Requires Phase 1 + Phase 2 to have already been run (an index must exist at
indexing/output/).
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from retrieval.hybrid_retriever import HybridRetriever


def main():
    parser = argparse.ArgumentParser(description="Phase 3 hybrid retrieval CLI")
    parser.add_argument("command", choices=["query"])
    parser.add_argument("question")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--candidate-k", type=int, default=20)
    args = parser.parse_args()

    retriever = HybridRetriever()
    results = retriever.retrieve(args.question, top_k=args.top_k, candidate_k=args.candidate_k)

    print(f'Query: "{args.question}"\n')
    print(f"-- Fused results (RRF over dense + lexical, top {args.top_k}) --")
    for rank, r in enumerate(results, 1):
        c = r.chunk
        loc = f"{c.paper_title} > {c.section}"
        if c.subsection:
            loc += f" > {c.subsection}"
        loc += f" (p.{c.page})"

        dense_str = f"dense #{r.dense_rank}" if r.dense_rank else "not in dense top-k"
        lexical_str = f"lexical #{r.lexical_rank}" if r.lexical_rank else "not in lexical top-k"

        print(f"\n  {rank}. [fused {r.fused_score:.4f}]  ({dense_str}, {lexical_str})")
        print(f"     {loc}")
        snippet = c.text[:150].replace("\n", " ")
        print(f"     {snippet}...")

    retriever.close()


if __name__ == "__main__":
    main()
