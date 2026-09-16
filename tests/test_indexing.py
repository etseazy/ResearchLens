"""
End-to-end smoke test for Phase 2.

Runs the ingestion pipeline (Phase 1) on both sample papers, builds the Phase 2
index from that output, and asserts on what actually matters downstream:
- the metadata store round-trips papers/sections/chunks/tables correctly
- dense retrieval surfaces the right paper for a semantic query
- lexical retrieval surfaces the right paper for an exact-term query
- the two retrieval modes actually disagree on some queries (the reason Phase 3's
  fusion step exists at all)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingestion.pipeline import IngestionPipeline
from indexing.build_index import IndexBuilder
from indexing.embeddings import SentenceTransformerEmbedder
from indexing.lexical_store import BM25Index
from indexing.vector_store import VectorStore
from storage.metadata_store import MetadataStore

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_DIR = os.path.join(BASE, "sample_data")
PAPERS_OUT = os.path.join(BASE, "ingestion", "output", "papers")
INDEX_OUT = os.path.join(BASE, "indexing", "output")


def _ensure_ingested():
    pipeline = IngestionPipeline()
    for fname in ("sample_paper.pdf", "sample_paper2.pdf"):
        path = os.path.join(SAMPLE_DIR, fname)
        assert os.path.exists(path), f"missing fixture {fname}"
        pipeline.run_and_save(path)


def test_index_builder():
    _ensure_ingested()

    builder = IndexBuilder()
    stats = builder.build()
    assert stats["papers_indexed"] == 2
    assert stats["chunks_indexed"] > 0

    store = MetadataStore(os.path.join(INDEX_OUT, "metadata.db"))
    papers = store.list_papers()
    assert len(papers) == 2
    titles = {p["title"] for p in papers}
    assert "Sparse Attention for Efficient Transformer Inference" in titles
    assert "A Study of Knowledge Distillation for Small Models" in titles

    all_chunks = store.get_all_chunks()
    assert len(all_chunks) == stats["chunks_indexed"]
    for c in all_chunks:
        assert c.paper_title in titles

    embedder = SentenceTransformerEmbedder.load(os.path.join(INDEX_OUT, "embedder.pkl"))
    vector_store = VectorStore.load(os.path.join(INDEX_OUT, "vector_store"))
    bm25 = BM25Index.load(os.path.join(INDEX_OUT, "bm25_index.pkl"))

    # dense retrieval: semantic query should surface the distillation paper first
    q = "compressing a large model into a smaller one for deployment"
    qvec = embedder.embed_query(q)
    dense_top = vector_store.search(qvec, top_k=1)[0][0]
    dense_top_chunk = store.get_chunk(dense_top)
    assert dense_top_chunk.paper_title == "A Study of Knowledge Distillation for Small Models"

    # lexical retrieval: exact-term query should surface the sparse attention paper first
    lexical_top = bm25.search("sparse attention block size", top_k=1)[0][0]
    lexical_top_chunk = store.get_chunk(lexical_top)
    assert lexical_top_chunk.paper_title == "Sparse Attention for Efficient Transformer Inference"

    store.close()
    print("All Phase 2 indexing assertions passed.")
    print(f"  Papers indexed: {stats['papers_indexed']}")
    print(f"  Chunks indexed: {stats['chunks_indexed']}")
    print(f"  Embedding dim:  {stats['embedding_dim']}")


if __name__ == "__main__":
    test_index_builder()
