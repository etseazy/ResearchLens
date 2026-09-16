#!/usr/bin/env python3
"""
FastAPI REST API for ResearchLens.

This file is only an API adapter around the existing ResearchLens core.
It does not reimplement ingestion, indexing, retrieval, reranking,
reasoning, verification, comparison, graph, or gap-analysis logic.

Run:
    uv run uvicorn api:app --reload --port 8000

Docs:
    http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ingestion.pipeline import IngestionPipeline
from indexing.build_index import IndexBuilder
from intelligence.comparison import PaperComparator
from intelligence.gap_analysis import ResearchGapAnalyzer
from intelligence.knowledge_graph import KnowledgeGraph
from intelligence.verification import ClaimVerifier
from reasoning.answer_pipeline import AnswerPipeline
from storage.metadata_store import MetadataStore


# ============================================================================
# APP
# ============================================================================

app = FastAPI(
    title="ResearchLens API",
    version="2.0.0",
    description="REST API for the ResearchLens scientific literature intelligence system.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================================
# PATHS
# ============================================================================

# Always resolve paths relative to api.py.
# This prevents Electron from breaking the backend simply because its
# working directory is different.
BASE_DIR = Path(__file__).resolve().parent
INDEX_DIR = BASE_DIR / "indexing" / "output"


# ============================================================================
# GLOBAL PIPELINES
# ============================================================================

_answer_pipeline: AnswerPipeline | None = None
_verifier: ClaimVerifier | None = None
_comparator: PaperComparator | None = None
_kg: KnowledgeGraph | None = None
_gap_analyzer: ResearchGapAnalyzer | None = None
_gap_store: MetadataStore | None = None


# ============================================================================
# HELPERS
# ============================================================================

def _index_is_ready() -> bool:
    """Check that the Phase 2 artifacts required by downstream components exist."""

    required = [
        INDEX_DIR / "metadata.db",
        INDEX_DIR / "embedder.pkl",
        INDEX_DIR / "bm25_index.pkl",
        INDEX_DIR / "vector_store",
    ]

    return all(path.exists() for path in required)


def _require_index() -> None:
    """Raise a useful error if the Phase 2 index does not exist."""

    if _index_is_ready():
        return

    raise HTTPException(
        status_code=400,
        detail=(
            "ResearchLens index is missing or incomplete. "
            "Run `uv run run_phase2.py build` first."
        ),
    )


def _ensure_pipelines() -> None:
    """
    Lazily initialize the Phase 5 and Phase 6 components.

    The actual ResearchLens components remain responsible for their own logic.
    """

    global _answer_pipeline
    global _verifier
    global _comparator
    global _kg
    global _gap_analyzer
    global _gap_store

    _require_index()

    if _answer_pipeline is None:
        _answer_pipeline = AnswerPipeline(
            index_dir=str(INDEX_DIR)
        )

    if _verifier is None:
        _verifier = ClaimVerifier()

    if _comparator is None:
        _comparator = PaperComparator()

    if _kg is None:
        _kg = KnowledgeGraph()

    if _gap_analyzer is None:
        _gap_store = MetadataStore(
            str(INDEX_DIR / "metadata.db")
        )
        _gap_analyzer = ResearchGapAnalyzer(_gap_store)


def _close_pipelines() -> None:
    """Close database-backed pipelines and clear cached objects."""

    global _answer_pipeline
    global _gap_analyzer
    global _gap_store

    if _answer_pipeline is not None:
        try:
            _answer_pipeline.close()
        except Exception:
            pass

    if _gap_store is not None:
        try:
            _gap_store.close()
        except Exception:
            pass

    _answer_pipeline = None
    _gap_analyzer = None
    _gap_store = None


def _jsonable(value: Any) -> Any:
    """
    Convert ResearchLens objects into JSON-safe Python values.

    This intentionally handles dataclasses generically instead of assuming
    particular internal fields on objects such as FormattedClaim.
    """

    if value is None:
        return None

    if isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, Path):
        return str(value)

    if is_dataclass(value):
        return _jsonable(asdict(value))

    if isinstance(value, dict):
        return {
            str(key): _jsonable(val)
            for key, val in value.items()
        }

    if isinstance(value, (list, tuple, set)):
        return [
            _jsonable(item)
            for item in value
        ]

    # Pydantic v2
    if hasattr(value, "model_dump") and callable(value.model_dump):
        return _jsonable(value.model_dump())

    # Pydantic v1
    if hasattr(value, "dict") and callable(value.dict):
        try:
            return _jsonable(value.dict())
        except TypeError:
            pass

    # Normal Python object
    if hasattr(value, "__dict__"):
        return {
            str(key): _jsonable(val)
            for key, val in vars(value).items()
            if not str(key).startswith("_")
        }

    # Final safe fallback
    return str(value)


def _serialize_claim(claim: Any) -> dict[str, Any]:
    """
    Serialize a CitationEngine FormattedClaim.

    IMPORTANT:
    We do not assume that FormattedClaim has `chunk_id`.

    Whatever fields the actual CitationEngine produces are preserved.
    Stable frontend aliases are added where possible.
    """

    serialized = _jsonable(claim)

    if not isinstance(serialized, dict):
        return {
            "text": str(serialized),
            "valid": False,
            "citations": [],
        }

    result = dict(serialized)

    # Text
    if "text" not in result:
        result["text"] = ""

    # Citation representation.
    #
    # Different versions of the citation layer may call this:
    #   citations
    #   citation
    #   evidence
    #   evidence_ids
    #
    # Preserve the original representation and expose `citations`.
    citations = result.get("citations")

    if citations is None:
        citations = result.get("citation")

    if citations is None:
        citations = result.get("evidence")

    if citations is None:
        citations = result.get("evidence_ids")

    if citations is None:
        citations = []

    result["citations"] = _jsonable(citations)

    # Validity
    if "valid" not in result:
        result["valid"] = False

    # Confidence / score compatibility
    if "confidence" not in result and "score" in result:
        result["confidence"] = result["score"]

    return result


def _success(**kwargs: Any) -> dict[str, Any]:
    """Standard successful API response."""
    return {
        "status": "success",
        **kwargs,
    }


def _failure(exc: Exception) -> dict[str, Any]:
    """Standard application-level error response."""
    return {
        "status": "error",
        "message": str(exc),
    }


# ============================================================================
# REQUEST MODELS
# ============================================================================

class AskRequest(BaseModel):
    query: str = Field(..., min_length=1)


class VerifyRequest(BaseModel):
    claim: str = Field(..., min_length=1)


class CompareRequest(BaseModel):
    paper_ids: list[str] = Field(..., min_length=1)

    dimensions: list[str] = Field(
        default_factory=lambda: [
            "Method",
            "Results",
            "Limitations",
        ]
    )


class GapsRequest(BaseModel):
    paper_ids: list[str] | None = None


# ============================================================================
# HEALTH
# ============================================================================

@app.get("/health")
async def health_check() -> dict[str, Any]:
    """
    Backend health check.

    This endpoint intentionally does not initialize the expensive ML pipeline.
    """

    return {
        "status": "ok",
        "index_exists": _index_is_ready(),
        "index_dir": str(INDEX_DIR),
    }


# ============================================================================
# PAPERS
# ============================================================================

@app.get("/papers")
async def list_papers() -> dict[str, Any]:
    """Return every paper currently stored in the metadata database."""

    metadata_db = INDEX_DIR / "metadata.db"

    if not metadata_db.exists():
        return {
            "status": "success",
            "papers": [],
        }

    store = MetadataStore(str(metadata_db))

    try:
        papers = store.list_papers()

        return _success(
            papers=_jsonable(papers)
        )

    except Exception as exc:
        return _failure(exc)

    finally:
        store.close()


@app.post("/papers/upload")
async def upload_paper(
    file: UploadFile = File(...)
) -> dict[str, Any]:
    """
    Upload and ingest a PDF.

    Flow:

        PDF
         ↓
        IngestionPipeline
         ↓
        structured paper record
         ↓
        IndexBuilder
         ↓
        rebuilt Phase 2 index
    """

    filename = file.filename or ""

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed.",
        )

    temporary_path: str | None = None

    try:
        # ------------------------------------------------------------
        # Save upload temporarily
        # ------------------------------------------------------------

        with tempfile.NamedTemporaryFile(
            suffix=".pdf",
            prefix="researchlens_",
            delete=False,
        ) as tmp:

            temporary_path = tmp.name

            content = await file.read()

            if not content:
                raise HTTPException(
                    status_code=400,
                    detail="Uploaded PDF is empty.",
                )

            tmp.write(content)

        # ------------------------------------------------------------
        # Phase 1 ingestion
        # ------------------------------------------------------------

        pipeline = IngestionPipeline()

        result = pipeline.ingest(
            temporary_path
        )

        # ------------------------------------------------------------
        # Close old index consumers before rebuilding
        # ------------------------------------------------------------

        _close_pipelines()

        # ------------------------------------------------------------
        # Phase 2 rebuild
        # ------------------------------------------------------------

        builder = IndexBuilder()

        stats = builder.build(
            output_dir=str(INDEX_DIR)
        )

        return _success(
            paper_id=result.paper_id,
            title=result.title,
            chunks=len(result.chunks),
            index=_jsonable(stats),
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Paper ingestion failed: {exc}",
        ) from exc

    finally:
        if temporary_path is not None:

            try:
                os.unlink(temporary_path)

            except FileNotFoundError:
                pass

            except OSError:
                pass


# ============================================================================
# PHASE 5 — QUESTION ANSWERING
# ============================================================================

@app.post("/query/answer")
async def ask_question(
    request: AskRequest
) -> dict[str, Any]:
    """
    Ask a scientific-literature question.

    The actual AnswerPipeline performs:

        retrieval
            ↓
        reranking
            ↓
        evidence selection
            ↓
        LLM reasoning
            ↓
        citation validation

    The API merely converts its result into JSON.
    """

    try:
        _ensure_pipelines()

        assert _answer_pipeline is not None

        answer = _answer_pipeline.ask(
            request.query
        )

        # ------------------------------------------------------------
        # IMPORTANT:
        #
        # answer.claims contains actual FormattedClaim objects.
        #
        # Do NOT assume:
        #
        #     claim.chunk_id
        #
        # because that is not part of the actual Answer contract.
        #
        # Instead serialize the complete object.
        # ------------------------------------------------------------

        claims = [
            _serialize_claim(claim)
            for claim in answer.claims
        ]

        return _success(
            query=answer.query,
            answer=answer.answer_text,
            claims=claims,
            uncertainties=_jsonable(
                answer.uncertainties
            ),
            source=answer.source,
            evidence_count=answer.evidence_count,
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Question answering failed: {exc}",
        ) from exc


# ============================================================================
# PHASE 6 — CLAIM VERIFICATION
# ============================================================================

@app.post("/query/verify")
async def verify_claim(
    request: VerifyRequest
) -> dict[str, Any]:
    """Verify a claim using the existing ClaimVerifier."""

    try:
        _ensure_pipelines()

        assert _verifier is not None

        result = _verifier.verify(
            request.claim
        )

        serialized = _jsonable(result)

        response: dict[str, Any] = {
            "status": "success",
            "claim": request.claim,
        }

        if isinstance(serialized, dict):
            response.update(serialized)

        else:
            response["result"] = serialized

        return response

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Claim verification failed: {exc}",
        ) from exc


# ============================================================================
# PHASE 6 — PAPER COMPARISON
# ============================================================================

@app.post("/compare")
async def compare_papers(
    request: CompareRequest
) -> dict[str, Any]:
    """Compare the selected papers."""

    try:
        _ensure_pipelines()

        assert _comparator is not None

        comparison = _comparator.compare(
            request.paper_ids,
            dimensions=request.dimensions,
        )

        return _success(
            paper_ids=request.paper_ids,
            dimensions=request.dimensions,
            comparison=_jsonable(comparison),
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Paper comparison failed: {exc}",
        ) from exc


# ============================================================================
# PHASE 6 — KNOWLEDGE GRAPH
# ============================================================================

@app.get("/graph")
async def get_knowledge_graph(
    entity: str | None = None
) -> dict[str, Any]:
    """
    Return the knowledge graph.

    If `entity` is supplied, return the focused entity graph.
    Otherwise return the complete graph.
    """

    try:
        _ensure_pipelines()

        assert _kg is not None

        if entity and entity.strip():

            graph = _kg.extract_entity_graph(
                entity.strip()
            )

        else:

            graph = _kg.extract_graph()

        serialized = _jsonable(graph)

        # ------------------------------------------------------------
        # Preserve the graph implementation's original representation.
        # ------------------------------------------------------------

        if not isinstance(serialized, dict):

            return _success(
                graph=serialized,
                nodes=[],
                edges=[],
            )

        entities = serialized.get(
            "entities",
            []
        )

        relationships = serialized.get(
            "relationships",
            []
        )

        # ------------------------------------------------------------
        # Convert entity names/objects to the simple node structure
        # used by the Electron frontend.
        # ------------------------------------------------------------

        nodes = []

        for item in entities:

            if isinstance(item, dict):

                node_id = (
                    item.get("id")
                    or item.get("name")
                    or item.get("label")
                )

                nodes.append(
                    {
                        **item,
                        "id": node_id,
                        "label": (
                            item.get("label")
                            or item.get("name")
                            or node_id
                        ),
                    }
                )

            else:

                nodes.append(
                    {
                        "id": item,
                        "label": item,
                    }
                )

        return _success(
            nodes=nodes,
            edges=relationships,

            # Preserve originals too.
            entities=entities,
            relationships=relationships,
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Knowledge graph query failed: {exc}",
        ) from exc


# ============================================================================
# PHASE 6 — RESEARCH GAPS
# ============================================================================

@app.post("/gaps")
async def research_gaps(
    request: GapsRequest
) -> dict[str, Any]:
    """
    Analyze recurring research gaps.

    The current ResearchGapAnalyzer owns corpus selection internally,
    so `paper_ids` is accepted by the API for frontend compatibility,
    but is not passed into `analyze()` because the actual analyzer
    interface does not expose such an argument.
    """

    try:
        _ensure_pipelines()

        assert _gap_analyzer is not None

        gaps = _gap_analyzer.analyze()

        return _success(
            gaps=_jsonable(gaps),
            paper_ids=request.paper_ids,
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Research-gap analysis failed: {exc}",
        ) from exc


# ============================================================================
# SHUTDOWN
# ============================================================================

@app.on_event("shutdown")
def shutdown_event() -> None:
    """Release SQLite-backed resources cleanly."""

    _close_pipelines()


# ============================================================================
# DIRECT EXECUTION
# ============================================================================

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        log_level="info",
    )