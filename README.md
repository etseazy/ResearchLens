# ResearchLens

A local academic research assistant with a real RAG pipeline:

```
PDF -> page-aware extraction (PyMuPDF) -> chunking
    -> embeddings (sentence-transformers) -> FAISS ─┐
    -> BM25 ────────────────────────────────────────┤
                    Reciprocal Rank Fusion <────────┘
    -> cross-encoder reranking -> evidence selection (3-5 passages)
    -> grounded LLM generation -> citation validation -> answer + cited pages
```

Everything runs on one machine. Storage is the filesystem plus JSON under `data/` (no database).

## Setup

Requirements: Python 3.10+, Node 18+.

### 1. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then edit .env (see below)
uvicorn main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev                        # http://localhost:5173
```

The dev server proxies `/api/*` to `http://localhost:8000`.

## What you must configure (backend/.env)

**LLM (required for chat and insights).** Any OpenAI-compatible endpoint:

| Provider | LLM_BASE_URL | LLM_API_KEY | LLM_MODEL |
|---|---|---|---|
| OpenAI | *(empty)* | your key | e.g. `gpt-4o-mini` |
| Ollama (local) | `http://localhost:11434/v1` | *(empty)* | e.g. `llama3.1` |
| OpenRouter | `https://openrouter.ai/api/v1` | your key | any listed model |
| Groq | `https://api.groq.com/openai/v1` | your key | e.g. `llama-3.3-70b-versatile` |

**Local models.** `all-MiniLM-L6-v2` (~90 MB) and `ms-marco-MiniLM-L-6-v2` (~90 MB) download from Hugging Face the
first time they are used, so the first import needs internet access and takes longer. If a model cannot be loaded, the
paper is marked *failed* and the UI shows the actual error.

**Semantic Scholar (optional).** Search works without a key but can hit rate limits. Set
`SEMANTIC_SCHOLAR_API_KEY` for higher limits.

`GET http://localhost:8000/health` shows which pieces are configured and loaded.

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/papers/upload` | Upload a PDF; indexing runs in the background |
| POST | `/papers/import-url` | Import an open-access PDF found via search |
| GET | `/papers`, `/papers/{id}` | Library / one paper |
| PATCH | `/papers/{id}` | Correct title, authors, year, venue, DOI |
| GET | `/papers/{id}/pdf` | The original PDF |
| POST | `/papers/{id}/chat` | `{ "question": "..." }` -> answer + evidence |
| GET | `/papers/{id}/insights` | Six cited sections (cached; `?refresh=true` regenerates) |
| GET | `/papers/{id}/citations` | IEEE, APA, MLA |
| GET | `/search?q=` | Semantic Scholar search |

## Behaviour worth knowing

- **Chunk size vs. embedding window.** `CHUNK_TOKENS=500` (estimated as words x 1.3) with `EMBEDDING_MAX_SEQ_LENGTH=512`
  so each chunk fits the embedding model's window. MiniLM was trained on shorter text (256 tokens by default), so
  larger chunks trade some embedding precision for more context. Go up to 800 tokens if you switch to a model with a
  longer window.
- **Chunks never cross pages**, so every chunk has exactly one page number for citations.
- **Insufficient evidence.** If the best reranked passage scores below `MIN_RERANK_SCORE` (cross-encoder logit,
  default -5), the LLM is not called and the answer says there is not enough evidence. Raise it to be stricter.
- **Citation validation.** Markers not matching a retrieved passage are removed. Each cited sentence must share at
  least `CITATION_SUPPORT_THRESHOLD` of its content words with the passages it cites; otherwise its citation is dropped
  and it is listed as unverified. Uncited factual sentences are flagged too. If no valid citation survives, the answer
  becomes "I couldn't find sufficient evidence...". This is a lexical support check, not full entailment checking.
- **Metadata** (title, authors, year, DOI) is extracted from the PDF only when it is actually found; otherwise it is
  left empty and citations mark it as unavailable. Use "Edit paper details" on the Citation Generator page to correct
  or complete it. Venue is never guessed.
- **Scanned PDFs** (images only) are rejected with an explicit error; there is no OCR.
- **Indexes rebuild themselves** on startup if `faiss.index`, `bm25.pkl` and `chunks.json` ever disagree.

## Tests

`cd backend && pytest` runs unit tests for the deterministic pieces (RRF, extraction + chunking with page numbers,
citation validation, citation formatting). They use no models and no network.

## Layout

```
backend/   main.py config.py models.py errors.py
           ingestion/ (pdf_parser, chunker)   retrieval/ (embeddings, vector_store, bm25, hybrid, reranker)
           generation/ (llm, prompts, citation_verifier)   services/   storage/paper_store.py
frontend/  src/{components,pages,services}, App.tsx
data/      papers/*.pdf  indexes/{faiss.index,bm25.pkl}  metadata/{papers.json,chunks.json,insights/}
```

## Running with a local MLX model (Apple Silicon)

```bash
pip install mlx-lm
mlx_lm.server --model mlx-community/Qwen3-14B-4bit --port 8080
```

Then in `backend/.env`:

```
LLM_BASE_URL=http://localhost:8080/v1
LLM_MODEL=mlx-community/Qwen3-14B-4bit
LLM_NO_THINK=true
```

`LLM_NO_THINK=true` appends Qwen3's `/no_think` switch so answers arrive without a reasoning phase (faster, and it
keeps the token budget for the answer). Any `<think>` blocks that do appear are stripped before citation validation.

## First run on a new machine

```bash
# backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then fill in LLM_* and (optional) SEMANTIC_SCHOLAR_API_KEY
uvicorn main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev               # http://localhost:5173
```

Notes:
- `.env` is intentionally not included (it holds secrets). Copy your existing `backend/.env` over, or create one from `.env.example`.
- For a local MLX model on Apple Silicon, also run `pip install mlx-lm` and start `mlx_lm.server` (see the MLX section above).
- `data/` already contains the indexed library (papers, FAISS/BM25 indexes, chunks, cached insights). It stays valid as long as `EMBEDDING_MODEL` and chunk settings are unchanged; delete `data/indexes/*` and `data/metadata/*` to re-import from scratch.
