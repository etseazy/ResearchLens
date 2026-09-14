#!/usr/bin/env python3
"""
CLI entry point for Phase 2: Structured Knowledge Store.

Usage:
    python run_phase2.py build                       # index everything in ingestion/output/papers/
    python run_phase2.py query "your question here"   # dense + lexical search, side by side

`query` deliberately shows dense and lexical results as two separate ranked lists
rather than combining them — Phase 3 is exactly the module that will fuse these
two lists into one (reciprocal rank fusion). Seeing them separately here is what
makes it obvious *why* fusion is needed: they don't always agree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from indexing.build_index import IndexBuilder, DEFAULT_OUTPUT_DIR
from indexing.embeddings import SentenceTransformerEmbedder
from indexing.lexical_store import BM25Index
from indexing.vector_store import VectorStore
from storage.metadata_store import MetadataStore


def cmd_build():
    builder = IndexBuilder()
    stats = builder.build()
    print("Index built.")
    print(f"  Papers indexed:  {stats['papers_indexed']}")
    print(f"  Chunks indexed:  {stats['chunks_indexed']}")
    print(f"  Embedding dim:   {stats['embedding_dim']}")
    print(f"  Output dir:      {stats['output_dir']}")


def _load_index(output_dir: str = DEFAULT_OUTPUT_DIR):
    db_path = os.path.join(output_dir, "metadata.db")
    if not os.path.exists(db_path):
        print("No index found. Run `python run_phase2.py build` first.")
        sys.exit(1)
    store = MetadataStore(db_path)
    embedder = SentenceTransformerEmbedder.load(os.path.join(output_dir, "embedder.pkl"))
    vector_store = VectorStore.load(os.path.join(output_dir, "vector_store"))
    bm25 = BM25Index.load(os.path.join(output_dir, "bm25_index.pkl"))
    return store, embedder, vector_store, bm25


def _print_results(label: str, results: list[tuple[str, float]], store: MetadataStore):
    print(f"\n-- {label} --")
    if not results:
        print("  (no results)")
        return
    for rank, (chunk_id, score) in enumerate(results, 1):
        chunk = store.get_chunk(chunk_id)
        if chunk is None:
            continue
        snippet = chunk.text[:110].replace("\n", " ")
        loc = f"{chunk.paper_title} > {chunk.section}"
        if chunk.subsection:
            loc += f" > {chunk.subsection}"
        loc += f" (p.{chunk.page})"
        print(f"  {rank}. [{score:.3f}] {loc}")
        print(f"     {snippet}...")


def cmd_query(question: str, top_k: int = 5):
    store, embedder, vector_store, bm25 = _load_index()

    query_vec = embedder.embed_query(question)
    dense_results = vector_store.search(query_vec, top_k=top_k)
    lexical_results = bm25.search(question, top_k=top_k)

    print(f'Query: "{question}"')
    _print_results("Dense (semantic) retrieval", dense_results, store)
    _print_results("Lexical (BM25) retrieval", lexical_results, store)

    dense_ids = {c for c, _ in dense_results}
    lexical_ids = {c for c, _ in lexical_results}
    overlap = dense_ids & lexical_ids
    print(
        f"\nOverlap: {len(overlap)}/{top_k} chunks appear in both lists. "
        f"Phase 3 will fuse these into a single ranked list."
    )
    store.close()


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("build", "query"):
        print(__doc__)
        sys.exit(1)

    if sys.argv[1] == "build":
        cmd_build()
    elif sys.argv[1] == "query":
        if len(sys.argv) < 3:
            print('Usage: python run_phase2.py query "your question"')
            sys.exit(1)
        cmd_query(sys.argv[2])


if __name__ == "__main__":
    main()
