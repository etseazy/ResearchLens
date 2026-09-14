#!/usr/bin/env python3
"""
CLI for Phase 5: Evidence-Grounded Reasoning & Citation Engine.

Usage:
    python run_phase5.py ask "your question" [--k N]

Uses the real Anthropic API if ANTHROPIC_API_KEY is set in the environment,
otherwise falls back automatically to the local extractive reasoner — the
output shows which one ran ("source: anthropic" / "source: extractive").
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from reasoning.answer_pipeline import AnswerPipeline


def main():
    parser = argparse.ArgumentParser(description="Phase 5 evidence-grounded Q&A CLI")
    parser.add_argument("command", choices=["ask"])
    parser.add_argument("question")
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("(No ANTHROPIC_API_KEY set — using the local extractive reasoner.)\n")

    pipeline = AnswerPipeline()
    result = pipeline.ask(args.question, k=args.k)

    print(f'Query: "{result.query}"')
    print(f"Source: {result.source}  |  Evidence used: {result.evidence_count}\n")
    print(f"Answer: {result.answer_text}\n")

    print("Claims:")
    for c in result.claims:
        flag = "" if c.valid else "  [INVALID CITATION — dropped]"
        print(f"  - {c.text} (confidence {c.confidence:.2f}){flag}")
        for cite in c.citations:
            print(f"      {cite}")

    if result.uncertainties:
        print("\nUncertainties:")
        for u in result.uncertainties:
            print(f"  - {u}")

    pipeline.close()


if __name__ == "__main__":
    main()
