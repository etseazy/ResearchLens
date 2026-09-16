#!/usr/bin/env python3
"""
CLI for Phase 4: Reranking & Evidence Selection.

Usage:
    python run_phase4.py query "your question" [--k N]

Requires Phase 1-3 to have already been run (an index must exist at
indexing/output/).
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from reranking.evidence_pipeline import EvidencePipeline


def main():
    parser = argparse.ArgumentParser(description="Phase 4 evidence selection CLI")
    parser.add_argument("command", choices=["query"])
    parser.add_argument("question")
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()

    pipeline = EvidencePipeline()
    evidence = pipeline.get_evidence(args.question, k=args.k)

    print(f'Query: "{args.question}"\n')
    print(f"-- Selected evidence set (reranked + MMR-diversified, top {args.k}) --")
    for i, item in enumerate(evidence, 1):
        loc = f"{item.paper_title} > {item.section}"
        if item.subsection:
            loc += f" > {item.subsection}"
        loc += f" (p.{item.page})"
        print(f"\n  {i}. [rerank score {item.relevance:.3f}] {loc}")
        print(f"     {item.text[:150]}...")

    pipeline.close()


if __name__ == "__main__":
    main()
