#!/usr/bin/env python3
"""
CLI for Phase 6: Layered Intelligence.

Usage:
    python run_phase6.py graph                             # summary of the whole entity graph
    python run_phase6.py graph --entity "sparse attention"  # papers + related entities for one entity
    python run_phase6.py verify "LoRA always matches full fine-tuning"
    python run_phase6.py compare <paper_id1> <paper_id2> ...
    python run_phase6.py gaps
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from intelligence.comparison import PaperComparator
from intelligence.gap_analysis import ResearchGapAnalyzer
from intelligence.knowledge_graph import KnowledgeGraph
from intelligence.verification import ClaimVerifier
from storage.metadata_store import MetadataStore

INDEX_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "indexing", "output")


def cmd_graph(args):
    store = MetadataStore(os.path.join(INDEX_DIR, "metadata.db"))
    kg = KnowledgeGraph.build(store)
    if args.entity:
        papers = kg.papers_for_entity(args.entity)
        related = kg.related_entities(args.entity)
        print(f'Entity: "{args.entity}"')
        print(f"  Mentioned in {len(papers)} paper(s):")
        for pid in papers:
            print(f"    - {kg.paper_titles.get(pid, pid)}")
        print(f"  Related entities (co-occur via a shared paper): {related or '(none found)'}")
    else:
        print(f"Knowledge graph: {len(kg.paper_titles)} papers, {len(kg.entities())} entities\n")
        for entity in kg.entities():
            papers = kg.papers_for_entity(entity)
            print(f"  {entity:32s} -> {len(papers)} paper(s)")
    store.close()


def cmd_verify(args):
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("(No ANTHROPIC_API_KEY set — using the local heuristic verifier. See module docstring")
        print(" in intelligence/verification.py for what this can and can't actually tell you.)\n")
    verifier = ClaimVerifier()
    v = verifier.verify(args.claim)
    print(f'Claim: "{args.claim}"\n')
    print(f"VERDICT: {v.verdict}  (confidence {v.confidence:.2f})")
    print(f"  Supporting evidence:    {len(v.supporting)}")
    print(f"  Contradicting evidence: {len(v.contradicting)}")
    print(f"\n{v.explanation}")
    verifier.close()


def cmd_compare(args):
    comparator = PaperComparator()
    cells = comparator.compare(args.paper_ids)
    seen_dims = []
    for c in cells:
        if c.dimension not in seen_dims:
            seen_dims.append(c.dimension)
    for dim in seen_dims:
        print(f"\n== {dim} ==")
        for c in cells:
            if c.dimension != dim:
                continue
            print(f"  {c.paper_title}:")
            print(f"    {c.text}")
            if c.citations:
                print(f"    {', '.join(c.citations)}")
    comparator.close()


def cmd_gaps(args):
    store = MetadataStore(os.path.join(INDEX_DIR, "metadata.db"))
    analyzer = ResearchGapAnalyzer(store)
    clusters = analyzer.analyze()
    if not clusters:
        print("No Limitations/Future Work sections found in the collection.")
        store.close()
        return
    print(f"Found {len(clusters)} recurring limitation theme(s):\n")
    for i, cluster in enumerate(clusters, 1):
        terms = ", ".join(cluster.theme_terms) if cluster.theme_terms else "(too little data to characterize)"
        print(f"{i}. Theme: {terms}")
        print(f"   Mentioned by: {', '.join(cluster.paper_titles)}")
        for c in cluster.chunks:
            print(f"     - [{c.paper_title}] {c.text[:100]}...")
        print()
    store.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    g = sub.add_parser("graph")
    g.add_argument("--entity", default=None)

    v = sub.add_parser("verify")
    v.add_argument("claim")

    c = sub.add_parser("compare")
    c.add_argument("paper_ids", nargs="+")

    sub.add_parser("gaps")

    args = parser.parse_args()
    {"graph": cmd_graph, "verify": cmd_verify, "compare": cmd_compare, "gaps": cmd_gaps}[args.command](args)


if __name__ == "__main__":
    main()
