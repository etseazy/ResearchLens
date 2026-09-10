# ResearchLens

**A scientific literature intelligence system.**

It is not "a RAG project." RAG is one mechanism inside it. What ResearchLens actually
does is convert a pile of scientific PDFs into structured, searchable knowledge — text,
tables, metadata, and a graph of entities/relations — and then applies multiple
retrieval and reasoning mechanisms over that knowledge to produce evidence-grounded
answers, verified claims, structured comparisons, and gap analyses, all traceable back
to an exact passage in an exact paper.

## Build Phases

| Phase | Name | Delivers |
|---|---|---|
| **1** | **Ingestion & Structure-Aware Representation** | PDF → a structured paper record: sections, tables, metadata, and tagged chunks. ✅ done |
| **2** | **Structured Knowledge Store** | Metadata DB + vector index + lexical index, built from Phase 1's paper records. ✅ done |
| **3** | **Hybrid Retrieval** | Dense + BM25 retrieval combined via reciprocal rank fusion. ✅ done |
| 4 | Reranking & Evidence Selection | Cross-encoder reranking + a non-redundant evidence set per query |
| 5 | Evidence-Grounded Reasoning & Citation Engine | LLM reasoning over evidence → structured, cited answers with confidence |
| 6 | Layered Intelligence | Knowledge graph reasoning, claim verification, paper comparison, research-gap analysis — new query modes on the Phase 1–5 backbone |

Each phase produces a working, testable artifact on disk or in a store — nothing is
"designed but not built." Phase *n+1* consumes the output of phase *n* directly.

## How phases integrate

Each phase talks to the next through a **durable artifact on disk**, not by
importing another phase's internal classes:

- **Phase 1 → Phase 2:** the contract is the `Paper` JSON schema written to
  `ingestion/output/papers/*.json`. `indexing/build_index.py` is the only module
  that reads it, and it does so as plain JSON — it never imports anything from
  `ingestion/`. Rewrite the whole parser and Phase 2 doesn't change, as long as
  the JSON shape is the same.
- **Phase 2 → Phase 3:** the contract is Phase 2's *output directory*
  (`indexing/output/`: `metadata.db`, `vector_store/`, `bm25_index.pkl`,
  `embedder.pkl`) — the same pattern as the Phase 1→2 JSON contract, just a
  directory of serialized stores instead of JSON files. `retrieval/hybrid_retriever.py`
  is the only module that loads it, and it only ever calls `vector_store.search()`
  and `bm25.search()` — the exact same calls Phase 2's own CLI made. Its only new
  contribution is fusing the two ranked lists it gets back.
- **Phase 3 → Phase 4 (next):** the contract will be `HybridRetriever.retrieve()`'s
  output — a ranked list of `RetrievalResult`s. Phase 4 will take that candidate
  list, rerank it with a cross-encoder, and select a non-redundant evidence set.
  It won't touch fusion or indexing internals either.

### Full build order (needed once per fresh checkout, or whenever you add papers)

```bash
python sample_data/make_sample_paper.py             # only needed to regenerate the fixture
python run_phase1.py sample_data/sample_paper.pdf    # ingest each paper you want indexed
python run_phase1.py sample_data/sample_paper2.pdf
python run_phase2.py build                           # index everything ingested so far
python run_phase3.py query "your question"            # now retrieval works
```

Phase 2's `build` reads whatever is in `ingestion/output/papers/` — if that's empty
(a fresh checkout, or after cleanup), `build` has nothing to index. Same logic
applies one level up: Phase 3 needs Phase 2's index to already exist at
`indexing/output/`, or `HybridRetriever` raises `FileNotFoundError` immediately
with a message telling you to run `run_phase2.py build` first — deliberately, so
a missing prerequisite fails loudly and immediately rather than silently
returning nothing.

This is why `run_phase2.py query` prints dense and lexical results as two
*separate* ranked lists instead of combining them — that combination is Phase 3's
job, and keeping them visibly separate here is what makes it obvious why fusion is
needed (they don't always agree — see the worked example below).

## Phase 1 — Ingestion & Structure-Aware Representation

**Goal:** turn a raw PDF into a `Paper` object that downstream phases can index,
retrieve from, and cite — never treating the paper as a flat blob of text.

```
PDF
 │
 ▼
PDFParser            → per-page words with position + font size (pdfplumber)
 │
 ▼
MetadataExtractor     → title, authors (first-page heuristics)
 │
 ▼
SectionDetector       → Abstract / Introduction / Method / Experiments / ... boundaries
 │
 ▼
TableExtractor        → structured tables (headers + rows), kept out of prose chunks
 │
 ▼
StructureAwareChunker → paragraph-level chunks, each tagged with
                         {paper_id, section, page, chunk_type}
 │
 ▼
Paper record (JSON)  → ingestion/output/papers/{paper_id}.json
```

### Layout

```
researchlens/
  ingestion/
    models.py     # Paper, Section, Table, Chunk dataclasses
    parser.py     # PDFParser — raw text/layout extraction via pdfplumber
    metadata.py   # MetadataExtractor — title/author heuristics
    sections.py   # SectionDetector — heading detection via font size + keyword match
    tables.py     # TableExtractor — structured table extraction
    chunker.py    # StructureAwareChunker — section-aware paragraph chunking
    pipeline.py   # IngestionPipeline — orchestrates the above, writes Paper JSON
  storage/
    schema.py           # SQLite schema (papers, sections, chunks, tables)
    metadata_store.py   # MetadataStore — structured reads/writes over that schema
  indexing/
    embeddings.py    # EmbeddingModel interface + TfidfSvdEmbedder (local LSA stand-in)
    vector_store.py  # VectorStore — numpy flat cosine-similarity index
    lexical_store.py # BM25Index — hand-implemented Okapi BM25
    build_index.py   # IndexBuilder — Phase 1 -> Phase 2 integration point
  retrieval/
    fusion.py            # reciprocal_rank_fusion() — generic, source-agnostic RRF
    hybrid_retriever.py  # HybridRetriever — Phase 2 -> Phase 3 integration point
  sample_data/
    make_sample_paper.py  # generates a synthetic test PDF (no external corpus needed)
    sample_paper2.pdf     # second synthetic paper, different topic, for retrieval contrast
  tests/
    test_ingestion.py     # phase 1 end-to-end smoke test
    test_indexing.py      # phase 2 end-to-end smoke test
    test_retrieval.py     # phase 3: RRF math unit test + end-to-end fusion test
  run_phase1.py            # CLI: python run_phase1.py path/to.pdf
  run_phase2.py            # CLI: python run_phase2.py build | query "..."
  run_phase3.py            # CLI: python run_phase3.py query "..." [--top-k N]
```

### Run it

```bash
python sample_data/make_sample_paper.py     # generates sample_data/sample_paper.pdf
python run_phase1.py sample_data/sample_paper.pdf
```

Output: `ingestion/output/papers/<paper_id>.json` — the canonical structured record
that Phase 2 (indexing) will consume.

## Phase 2 — Structured Knowledge Store

**Goal:** turn the Phase 1 paper records into three queryable stores — a
structured metadata DB and two independent retrieval indexes — and prove they
give genuinely different answers, which is the whole reason Phase 3 exists.

```
ingestion/output/papers/*.json  (Phase 1 output — the only input Phase 2 reads)
                 │
                 ▼
          IndexBuilder
                 │
   ┌─────────────┼──────────────┐
   ▼             ▼              ▼
MetadataStore  VectorStore    BM25Index
(SQLite)       (numpy, LSA    (Okapi BM25,
               embeddings)    hand-implemented)
```

- **`storage/metadata_store.py`** — SQLite-backed store for papers, sections,
  chunks, and tables. This is what resolves a bare `chunk_id` back into a full
  citation (paper title, section, page) — the retrieval indexes only ever deal in
  IDs and scores, never in the text/metadata itself.
- **`indexing/embeddings.py`** — `EmbeddingModel` interface, implemented today by
  `TfidfSvdEmbedder` (TF-IDF → truncated SVD, i.e. classic LSA). This sandbox has
  no network access to download real embedding model weights, so this is a
  genuine but weaker semantic signal than a neural encoder — it catches
  topical/co-occurrence similarity well, paraphrase-level similarity less
  reliably. Swapping in `sentence-transformers` or an API embedding endpoint
  later is a one-line change: implement the same 4-method interface, nothing else
  in Phase 2+ needs to know the difference.
- **`indexing/vector_store.py`** — flat numpy cosine-similarity index. Stand-in
  for pgvector/Qdrant; the interface is what future phases depend on.
- **`indexing/lexical_store.py`** — Okapi BM25, hand-implemented (not the
  `rank-bm25` package, to avoid an unnecessary dependency for something this
  central). Catches exact terms, model names, hyperparameters that a semantic
  embedder can blur.
- **`indexing/build_index.py`** — the Phase 1/2 integration point. Reads the
  Paper JSON files, populates all three stores. Doesn't import anything from
  `ingestion/`.

### Run it

```bash
python run_phase2.py build                                # indexes everything in ingestion/output/papers/
python run_phase2.py query "how can we reduce memory cost of model inference"
```

Example output — dense and lexical retrieval genuinely disagree:

```
-- Dense (semantic) retrieval --
  1. Sparse Attention ... > Abstract
  2. Sparse Attention ... > Front Matter
  3. Knowledge Distillation ... > Experiments
  ...

-- Lexical (BM25) retrieval --
  1. Sparse Attention ... > Abstract
  2. Sparse Attention ... > Conclusion
  3. Knowledge Distillation ... > Experiments
  ...

Overlap: 3/5 chunks appear in both lists.
```

That gap between the two ranked lists is not a bug — it's the reason Phase 3
(hybrid fusion) is a real component and not a formality.

## Phase 3 — Hybrid Retrieval

**Goal:** combine dense and lexical retrieval into one ranked list using
Reciprocal Rank Fusion (RRF) — without ever needing the two scoring scales
(cosine similarity vs. BM25 score) to be comparable, since RRF only looks at
*rank order*, not raw scores.

```
query
  │
  ├── VectorStore.search()  → dense candidates  (top 20)
  ├── BM25Index.search()    → lexical candidates (top 20)
  │
  ▼
reciprocal_rank_fusion({"dense": [...], "lexical": [...]})
  │
  ▼
fused ranking (top_k) → resolved to full chunks via MetadataStore
```

- **`retrieval/fusion.py`** — `reciprocal_rank_fusion()`. Pure function, no I/O:
  takes any number of named rankings (`{"dense": [...], "lexical": [...]}`),
  returns a fused, score-sorted list with each result's per-source rank attached
  for transparency. Deliberately source-agnostic — Phase 6 can fold in a
  knowledge-graph ranking as a third input with no changes here.
- **`retrieval/hybrid_retriever.py`** — `HybridRetriever`, the Phase 2→3
  integration point. Loads Phase 2's output directory, calls
  `vector_store.search()` and `bm25.search()`, fuses the results.

### Run it

```bash
python run_phase3.py query "how can we reduce memory cost of model inference" --top-k 6
```

Each result shows its fused score *and* where it came from:

```
1. [fused 0.0328]  (dense #1, lexical #1)
   Sparse Attention ... > Abstract
2. [fused 0.0317]  (dense #3, lexical #3)
   Knowledge Distillation ... > Experiments
```

### A real limitation this surfaced, not glossed over

On the current synthetic corpus, a short two-word "Front Matter" (title) chunk
occasionally outranks a substantive Conclusion chunk — verified by hand:
`1/(60+2) + 1/(60+7) = 0.0311` vs. `1/(60+8) + 1/(60+2) = 0.0308`. The fusion math
is correct; the actual problem is upstream — the LSA embedder gives that short,
generic title chunk an inflated similarity score on this small a corpus. This is
exactly the kind of low-information candidate a **cross-encoder reranker** (Phase
4) is designed to catch, since it scores `(query, passage)` pairs directly instead
of relying on embedding similarity alone. Noted here deliberately rather than
tuned away, since it's real signal for why Phase 4 exists.
