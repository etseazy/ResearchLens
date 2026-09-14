#!/usr/bin/env python3
"""
CLI entry point for Phase 1: Ingestion & Structure-Aware Representation.

Usage:
    python run_phase1.py path/to/paper.pdf
"""

import json
import sys

from ingestion.pipeline import IngestionPipeline


def main():
    if len(sys.argv) != 2:
        print("Usage: python run_phase1.py path/to/paper.pdf")
        sys.exit(1)

    pdf_path = sys.argv[1]
    pipeline = IngestionPipeline()
    out_path = pipeline.run_and_save(pdf_path)

    with open(out_path) as f:
        record = json.load(f)

    n_chunks = sum(len(s["chunks"]) for s in record["sections"])
    print(f"Paper ID:   {record['paper_id']}")
    print(f"Title:      {record['title']}")
    print(f"Authors:    {', '.join(record['authors'])}")
    print(f"Pages:      {record['num_pages']}")
    print(f"Sections:   {len(record['sections'])}  ->  {[s['name'] for s in record['sections']]}")
    print(f"Chunks:     {n_chunks}")
    print(f"Tables:     {len(record['tables'])}")
    print(f"\nSaved structured paper record to: {out_path}")


if __name__ == "__main__":
    main()
