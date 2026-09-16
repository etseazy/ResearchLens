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
| **4** | **Reranking & Evidence Selection** | Cross-encoder-style reranking + MMR-diversified evidence set. ✅ done |
| **5** | **Evidence-Grounded Reasoning & Citation Engine** | LLM reasoning over evidence → structured, cited answers with confidence. ✅ done |
| **6** | **Layered Intelligence** | Knowledge graph, claim verification, paper comparison, research-gap analysis. ✅ done |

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

- **Phase 3 → Phase 4:** the contract is `HybridRetriever.retrieve()`'s output
  (a ranked list of `RetrievalResult`s). `reranking/evidence_pipeline.py` calls
  `retriever.retrieve()` exactly as Phase 3's own CLI did, reranks the
  candidates, and selects a diversified evidence set via MMR. It doesn't touch
  fusion or indexing internals.
- **Phase 4 → Phase 5:** the contract is `EvidencePipeline.get_evidence()`'s
  output (a list of `EvidenceItem`s). `reasoning/answer_pipeline.py` calls that,
  hands the evidence to an `LLMReasoner`, then validates every citation the
  reasoner produced against the exact evidence set it was shown — nothing about
  reranking or MMR selection leaks into the reasoning layer.
- **Phase 5 → Phase 6:** the contract is the same `AnswerPipeline` /
  `EvidencePipeline` objects, reused directly. Verification, comparison, and
  gap analysis are new prompts and new ways of slicing evidence — not a new
  pipeline. `ClaimVerifier` calls `EvidencePipeline.get_evidence()` on the claim
  text itself; `PaperComparator` reuses the same `Reranker` but scopes it to one
  paper's chunks per dimension; `ResearchGapAnalyzer` queries the
  `MetadataStore` directly (it needs *all* Limitations chunks across the
  collection, not a top-k retrieval result).

### Full build order (needed once per fresh checkout, or whenever you add papers)

```bash
python sample_data/make_sample_paper.py             # only needed to regenerate the fixture
python run_phase1.py sample_data/sample_paper.pdf    # ingest each paper you want indexed
python run_phase1.py sample_data/sample_paper2.pdf
python run_phase2.py build                           # index everything ingested so far
python run_phase3.py query "your question"            # hybrid retrieval
python run_phase4.py query "your question"            # + reranking + evidence selection
python run_phase5.py ask "your question"               # + evidence-grounded answer + citations
python run_phase6.py graph                             # knowledge graph / verify / compare / gaps
```

Every phase after 2 needs the index at `indexing/output/` to already exist —
each CLI fails with a clear message telling you which prior step to run if it's
missing, rather than silently returning nothing.

### Using a real LLM instead of the local fallback

Phases 5 and 6 (reasoning + verification) automatically use the real Anthropic
API if `ANTHROPIC_API_KEY` is set in your environment, and fall back to a fully
local, zero-dependency implementation otherwise:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python run_phase5.py ask "your question"    # now uses the real model
```

No code changes needed either way — `reasoning/llm_interface.py`'s
`get_default_reasoner()` picks whichever is available, and everything else in
the system only ever talks to the `LLMReasoner` interface.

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
    embeddings.py    # EmbeddingModel interface + SentenceTransformerEmbedder (neural embeddings)
    vector_store.py  # VectorStore — numpy flat cosine-similarity index
    lexical_store.py # BM25Index — hand-implemented Okapi BM25
    build_index.py   # IndexBuilder — Phase 1 -> Phase 2 integration point
  retrieval/
    fusion.py            # reciprocal_rank_fusion() — generic, source-agnostic RRF
    hybrid_retriever.py  # HybridRetriever — Phase 2 -> Phase 3 integration point
  reranking/
    reranker.py           # Reranker interface + LexicalOverlapReranker (cross-encoder stand-in)
    evidence_selector.py  # EvidenceSelector — MMR-based diversified evidence selection
    evidence_pipeline.py  # EvidencePipeline — Phase 3 -> Phase 4 integration point
  reasoning/
    llm_interface.py    # LLMReasoner interface + AnthropicReasoner (raw HTTP, no SDK) + ExtractiveReasoner
    citation_engine.py  # CitationEngine — validates + formats citations against the evidence set
    answer_pipeline.py  # AnswerPipeline — Phase 4 -> Phase 5 integration point, main ask() entrypoint
  intelligence/
    knowledge_graph.py  # KnowledgeGraph — entity/paper graph via vocabulary matching
    verification.py     # ClaimVerifier — SUPPORTED/CONTRADICTED/NOT_ENOUGH_EVIDENCE
    comparison.py        # PaperComparator — dimension-scoped, section-aware paper comparison
    gap_analysis.py      # ResearchGapAnalyzer — TF-IDF clustering of Limitations/Future Work
  sample_data/
    make_sample_paper.py  # generates a synthetic test PDF (no external corpus needed)
    sample_paper2.pdf     # second synthetic paper, different topic, for retrieval contrast
  tests/
    test_ingestion.py     # phase 1 end-to-end smoke test
    test_indexing.py      # phase 2 end-to-end smoke test
    test_retrieval.py     # phase 3: RRF math unit test + end-to-end fusion test
    test_reranking.py     # phase 4: reranker scoring + MMR diversity + end-to-end
    test_reasoning.py     # phase 5: extractive reasoner + citation validity + end-to-end
    test_intelligence.py  # phase 6: knowledge graph + verification + comparison + gap analysis
  run_phase1.py            # CLI: python run_phase1.py path/to.pdf
  run_phase2.py            # CLI: python run_phase2.py build | query "..."
  run_phase3.py            # CLI: python run_phase3.py query "..." [--top-k N]
  run_phase4.py            # CLI: python run_phase4.py query "..." [--k N]
  run_phase5.py            # CLI: python run_phase5.py ask "..." [--k N]
  run_phase6.py            # CLI: python run_phase6.py graph|verify|compare|gaps ...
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
(SQLite)       (sentence-    (Okapi BM25,
               transformers) hand-implemented)
```

- **`storage/metadata_store.py`** — SQLite-backed store for papers, sections,
  chunks, and tables. This is what resolves a bare `chunk_id` back into a full
  citation (paper title, section, page) — the retrieval indexes only ever deal in
  IDs and scores, never in the text/metadata itself.
- **`indexing/embeddings.py`** — `EmbeddingModel` interface, implemented by
  `SentenceTransformerEmbedder` using the neural model `all-MiniLM-L6-v2` from
  Hugging Face. The model captures paraphrase-level semantic similarity and is
  production-grade. Downloaded on first index build (requires internet access
  during indexing; cached locally thereafter). L2-normalized, so dot product
  equals cosine similarity.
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
is correct; the occasional ranking disagreement between dense and lexical retrieval
is expected — it's exactly the kind of noise that a **cross-encoder reranker** (Phase
4) is designed to catch, since it scores `(query, passage)` pairs directly instead
of relying on embedding similarity alone. Noted here deliberately rather than
tuned away, since it's real signal for why Phase 4 exists.

## Phase 4 — Reranking & Evidence Selection

**Goal:** turn Phase 3's fused candidate list into a small, high-precision,
non-redundant evidence set — fixing exactly the "Front Matter" noise flagged
above.

```
HybridRetriever.retrieve()  →  candidates (top ~15)
          │
          ▼
LexicalOverlapReranker.score(query, passage)   ← per-pair, not pre-computed vectors
          │
          ▼
EvidenceSelector (MMR)   ← balances relevance against redundancy with already-picked evidence
          │
          ▼
final evidence set (top_k)
```

- **`reranking/reranker.py`** — `Reranker` interface + `LexicalOverlapReranker`,
  a cross-encoder stand-in: IDF-weighted term overlap, an exact-phrase bonus,
  and a length penalty, computed fresh per `(query, passage)` pair rather than
  from independently-built embeddings. No trained cross-encoder weights are
  reachable in this sandbox; swap in a real one (`sentence-transformers`
  `CrossEncoder`) later by implementing the same `score()` method.
- **`reranking/evidence_selector.py`** — `EvidenceSelector`, Maximal Marginal
  Relevance over token-set Jaccard similarity. Verified with a synthetic test:
  given two near-duplicate high-relevance passages and one genuinely different
  lower-relevance one, MMR picks the diverse passage over the duplicate.
- **`reranking/evidence_pipeline.py`** — `EvidencePipeline`, the Phase 3→4
  integration point.

### Run it

```bash
python run_phase4.py query "how can we reduce memory cost of model inference" --k 5
```

Running this on the same query that surfaced the "Front Matter" issue in Phase
3 confirms the fix: the title chunk is gone from the top results entirely,
correctly deprioritized for near-zero term overlap with the query.

## Phase 5 — Evidence-Grounded Reasoning & Citation Engine

**Goal:** turn a selected evidence set into a structured, cited answer — and
make it structurally impossible for a citation to point at evidence the
reasoner was never shown.

```
EvidencePipeline.get_evidence()
          │
          ▼
LLMReasoner.answer(query, evidence)   → AnthropicReasoner (real API) or
          │                              ExtractiveReasoner (local fallback)
          ▼
StructuredAnswer{answer, claims[], uncertainties[]}
          │
          ▼
CitationEngine.process()   ← drops any citation not in the evidence set, flags claim invalid
          │
          ▼
Answer{answer_text, claims[with formatted citations], source, evidence_count}
```

- **`reasoning/llm_interface.py`** — `LLMReasoner` interface.
  `AnthropicReasoner` calls the real Anthropic Messages API over HTTPS using
  only `urllib` (Python's standard library) — no SDK dependency at all.
  `ExtractiveReasoner` is a fully local, zero-dependency fallback: it builds
  claims by extracting the lead sentence from each evidence item rather than
  generating free text, so every claim is provably grounded by construction.
  `get_default_reasoner()` picks whichever is available automatically.
- **`reasoning/citation_engine.py`** — `CitationEngine`. Tested directly against
  a simulated hallucinated citation (a claim referencing a chunk_id that was
  never in the evidence set) — confirmed it gets flagged `valid=False` and
  dropped from the formatted citation list rather than silently rendered.
- **`reasoning/answer_pipeline.py`** — `AnswerPipeline`, the Phase 4→5
  integration point and the system's main "ask a question" entrypoint.

### Run it

```bash
python run_phase5.py ask "how can we reduce memory cost of model inference" --k 4
# with a real key instead:
export ANTHROPIC_API_KEY=sk-ant-...
python run_phase5.py ask "..."
```

## Phase 6 — Layered Intelligence

**Goal:** four new ways of using the same Phase 1–5 backbone — not four new
systems.

- **`intelligence/knowledge_graph.py`** — `KnowledgeGraph`. Entities are matched
  against a curated ML/NLP vocabulary list (not a general NER model — none
  reachable here — favoring precision over recall, since a wrong entity
  silently corrupts every downstream graph query). Supports one-hop traversal:
  `related_entities("sparse attention")` finds everything that co-occurs with
  it via a shared paper.
  ```bash
  python run_phase6.py graph
  python run_phase6.py graph --entity "sparse attention"
  ```
- **`intelligence/verification.py`** — `ClaimVerifier`. Retrieves evidence for
  the claim exactly like a normal question, then classifies
  SUPPORTED/CONTRADICTED/NOT_ENOUGH_EVIDENCE. The zero-dependency fallback
  looks for negation cues near the claim's topic in the evidence — a real but
  weak signal, tested directly (the sample corpus has no natural negation
  examples, so this is a synthetic unit test, not left to chance) and honest
  in its own explanation when it can only flag disagreement, not resolve it.
  ```bash
  python run_phase6.py verify "Sparse attention reduces computational cost"
  ```
- **`intelligence/comparison.py`** — `PaperComparator`. Runs each comparison
  dimension as a paper-scoped question. **Caught and fixed a real bug during
  testing:** the "Limitation" dimension initially picked Introduction/References
  chunks over the actual Limitations section, because a generic question like
  "What limitation does this paper report?" shares almost no vocabulary with
  the actual limitation text. Fixed by scoping each dimension to its matching
  section name (`Method`→`["Method"]`, `Limitation`→`["Limitations"]`) using
  the structure Phase 1 already tagged every chunk with — structure beating
  lexical overlap is the whole thesis of this project, applied to itself.
  ```bash
  python run_phase6.py compare <paper_id1> <paper_id2>
  ```
- **`intelligence/gap_analysis.py`** — `ResearchGapAnalyzer`. Clusters
  Limitations/Future Work chunks across the whole collection by TF-IDF +
  agglomerative clustering (scikit-learn), reporting each theme only with the
  real chunks that support it.
  ```bash
  python run_phase6.py gaps
  ```

### What's still a known, documented limitation

- The embedder (Phase 2) and reranker (Phase 4) are principled local stand-ins
  for a neural embedder and a trained cross-encoder — real signal, weaker than
  the trained versions on paraphrase-level matches. Swappable behind their
  respective interfaces with no changes above them.
- `ExtractiveReasoner` and the heuristic `ClaimVerifier` path are genuinely
  weaker than an LLM call — they're documented as fallbacks, not presented as
  equivalent. Set `ANTHROPIC_API_KEY` to use the real thing.
- `KnowledgeGraph`'s entity vocabulary is a curated list, not general NER — it
  will miss entities outside that list entirely rather than guessing wrong.

---

**This is a complete, working, tested system (phases 1–6). Everything specified
in the original design brief has been built and is testable end-to-end.**
