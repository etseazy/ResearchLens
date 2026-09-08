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
| **1** | **Ingestion & Structure-Aware Representation** | PDF → a structured paper record: sections, tables, metadata, and tagged chunks. *(this phase)* |
| 2 | Structured Knowledge Store | Vector index + lexical index + metadata DB built from paper records |
| 3 | Hybrid Retrieval | Dense + BM25 retrieval combined via reciprocal rank fusion |
| 4 | Reranking & Evidence Selection | Cross-encoder reranking + a non-redundant evidence set per query |
| 5 | Evidence-Grounded Reasoning & Citation Engine | LLM reasoning over evidence → structured, cited answers with confidence |
| 6 | Layered Intelligence | Knowledge graph reasoning, claim verification, paper comparison, research-gap analysis — new query modes on the Phase 1–5 backbone |

Each phase produces a working, testable artifact on disk or in a store — nothing is
"designed but not built." Phase *n+1* consumes the output of phase *n* directly.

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
  sample_data/
    make_sample_paper.py  # generates a synthetic test PDF (no external corpus needed)
  tests/
    test_ingestion.py     # end-to-end smoke test + assertions on the output
  run_phase1.py            # CLI entry point: python run_phase1.py path/to.pdf
```

### Run it

```bash
python sample_data/make_sample_paper.py     # generates sample_data/sample_paper.pdf
python run_phase1.py sample_data/sample_paper.pdf
```

Output: `ingestion/output/papers/<paper_id>.json` — the canonical structured record
that Phase 2 (indexing) will consume.
