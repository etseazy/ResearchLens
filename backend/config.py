"""All configuration comes from environment variables (backend/.env is loaded if present)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _str(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _int(name: str, default: int) -> int:
    return int(_str(name) or default)


def _float(name: str, default: float) -> float:
    return float(_str(name) or default)


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    # LLM
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_temperature: float
    llm_max_tokens: int
    llm_timeout: float
    llm_no_think: bool
    # local models
    embedding_model: str
    embedding_max_seq_length: int
    reranker_model: str
    # chunking
    chunk_tokens: int
    chunk_overlap_tokens: int
    # retrieval
    semantic_top_k: int
    bm25_top_k: int
    rrf_k: int
    evidence_max: int
    min_rerank_score: float
    citation_support_threshold: float
    # external
    semantic_scholar_api_key: str
    # server
    max_upload_mb: int
    cors_origins: list[str]

    @property
    def papers_dir(self) -> Path:
        return self.data_dir / "papers"

    @property
    def indexes_dir(self) -> Path:
        return self.data_dir / "indexes"

    @property
    def metadata_dir(self) -> Path:
        return self.data_dir / "metadata"


@lru_cache
def get_settings() -> Settings:
    data_dir = Path(_str("DATA_DIR") or BASE_DIR.parent / "data").resolve()
    settings = Settings(
        data_dir=data_dir,
        llm_base_url=_str("LLM_BASE_URL"),
        llm_api_key=_str("LLM_API_KEY"),
        llm_model=_str("LLM_MODEL", "gpt-4o-mini"),
        llm_temperature=_float("LLM_TEMPERATURE", 0.1),
        llm_max_tokens=_int("LLM_MAX_TOKENS", 700),
        llm_timeout=_float("LLM_TIMEOUT_SECONDS", 60),
        llm_no_think=_str("LLM_NO_THINK").lower() in ("1", "true", "yes"),
        embedding_model=_str("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
        embedding_max_seq_length=_int("EMBEDDING_MAX_SEQ_LENGTH", 512),
        reranker_model=_str("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"),
        chunk_tokens=_int("CHUNK_TOKENS", 500),
        chunk_overlap_tokens=_int("CHUNK_OVERLAP_TOKENS", 80),
        semantic_top_k=_int("SEMANTIC_TOP_K", 10),
        bm25_top_k=_int("BM25_TOP_K", 10),
        rrf_k=_int("RRF_K", 60),
        evidence_max=_int("EVIDENCE_MAX_PASSAGES", 5),
        min_rerank_score=_float("MIN_RERANK_SCORE", -5.0),
        citation_support_threshold=_float("CITATION_SUPPORT_THRESHOLD", 0.3),
        semantic_scholar_api_key=_str("SEMANTIC_SCHOLAR_API_KEY"),
        max_upload_mb=_int("MAX_UPLOAD_MB", 50),
        cors_origins=[o.strip() for o in _str("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()],
    )
    for d in (settings.papers_dir, settings.indexes_dir, settings.metadata_dir):
        d.mkdir(parents=True, exist_ok=True)
    return settings
