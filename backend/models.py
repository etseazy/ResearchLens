from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class Paper(BaseModel):
    id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: Optional[str] = None
    filename: str
    pages: int = 0
    status: Literal["processing", "indexed", "failed"] = "processing"
    error: Optional[str] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    abstract: Optional[str] = None
    venue: Optional[str] = None
    url: Optional[str] = None
    source: Literal["upload", "semantic_scholar"] = "upload"
    file_hash: Optional[str] = None
    chunk_count: int = 0
    added_at: str = ""


class Chunk(BaseModel):
    chunk_id: str
    paper_id: str
    page_number: int
    text: str


class PaperUpdate(BaseModel):
    title: Optional[str] = None
    authors: Optional[list[str]] = None
    year: Optional[str] = None
    venue: Optional[str] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None


class ImportUrlRequest(BaseModel):
    pdf_url: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: Optional[str] = None
    venue: Optional[str] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    abstract: Optional[str] = None
    url: Optional[str] = None


class EvidenceItem(BaseModel):
    citation_id: int  # the [n] shown in the answer
    chunk_id: str
    paper_id: str
    title: str
    page: int
    text: str
    score: float  # sigmoid(cross-encoder logit), 0..1
    raw_score: float  # cross-encoder logit


class RetrievalStats(BaseModel):
    semantic_hits: int
    bm25_hits: int
    fused_candidates: int
    reranked: int
    selected: int
    top_rerank_score: Optional[float] = None


class UnverifiedStatement(BaseModel):
    text: str
    reason: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class ChatResponse(BaseModel):
    status: Literal["verified", "partially_verified", "insufficient_evidence"]
    answer: str
    evidence: list[EvidenceItem]
    citations_used: list[int]
    removed_invalid_citations: list[int]
    unverified_statements: list[UnverifiedStatement]
    retrieval: RetrievalStats


class InsightSection(BaseModel):
    key: str
    title: str
    status: Literal["verified", "partially_verified", "insufficient_evidence", "error"]
    text: str
    evidence: list[EvidenceItem] = Field(default_factory=list)
    citations_used: list[int] = Field(default_factory=list)
    unverified_statements: list[UnverifiedStatement] = Field(default_factory=list)
    error: Optional[str] = None


class InsightsResponse(BaseModel):
    paper_id: str
    sections: list[InsightSection]
    generated_at: str


class CitationResponse(BaseModel):
    paper_id: str
    ieee: str
    apa: str
    mla: str
    missing_fields: list[str]


class SearchResult(BaseModel):
    source_id: str
    title: str
    authors: list[str]
    year: Optional[str] = None
    abstract: Optional[str] = None
    venue: Optional[str] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    url: Optional[str] = None
    pdf_url: Optional[str] = None


class SearchResponse(BaseModel):
    configured: bool
    provider: str = "semantic_scholar"
    message: Optional[str] = None
    results: list[SearchResult] = Field(default_factory=list)
