"""ResearchLens API."""
from __future__ import annotations

import logging

from fastapi import BackgroundTasks, FastAPI, File, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from config import get_settings
from errors import ResearchLensError
from generation.llm import LLMClient
from models import (
    ChatRequest, ChatResponse, CitationResponse, ImportUrlRequest, InsightsResponse,
    Paper, PaperUpdate, SearchResponse,
)
from retrieval.bm25 import BM25Index
from retrieval.embeddings import Embedder
from retrieval.hybrid import HybridRetriever
from retrieval.reranker import Reranker
from retrieval.vector_store import VectorStore
from services.chat_service import ChatService
from services.citation_service import CitationService
from services.insights_service import InsightsService
from services.paper_service import PaperService
from services.search_service import SearchService
from storage.paper_store import PaperStore

logging.basicConfig(level=logging.INFO)

settings = get_settings()
store = PaperStore(settings.metadata_dir)
embedder = Embedder(settings)
vectors = VectorStore(settings.indexes_dir / "faiss.index")
bm25 = BM25Index(settings.indexes_dir / "bm25.pkl")
reranker = Reranker(settings)
llm = LLMClient(settings)
retriever = HybridRetriever(settings, embedder, vectors, bm25)

papers = PaperService(settings, store, embedder, vectors, bm25)
chat = ChatService(settings, papers, retriever, reranker, llm)
insights = InsightsService(settings, chat, llm)
citations = CitationService()
search = SearchService(settings)

app = FastAPI(title="ResearchLens")
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"]
)


@app.exception_handler(ResearchLensError)
async def handle_app_error(_: Request, exc: ResearchLensError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.get("/health")
def health():
    return {
        "status": "ok",
        "llm_configured": llm.configured,
        "llm_model": settings.llm_model,
        "embedding_model": settings.embedding_model,
        "embedding_loaded": embedder.loaded,
        "reranker_model": settings.reranker_model,
        "reranker_loaded": reranker.loaded,
        "index_error": papers.index_error,
        "chunks": store.chunk_count,
        "search_provider_configured": search.provider.configured,
    }


@app.post("/papers/upload", response_model=Paper, status_code=202)
def upload_paper(background: BackgroundTasks, file: UploadFile = File(...)):
    paper, start = papers.create_from_upload(file.filename or "paper.pdf", file.file.read())
    if start:
        background.add_task(papers.ingest, paper.id)
    return paper


@app.post("/papers/import-url", response_model=Paper, status_code=202)
def import_paper_from_url(req: ImportUrlRequest, background: BackgroundTasks):
    paper = papers.create_from_url(req)
    background.add_task(papers.ingest, paper.id, req.pdf_url)
    return paper


@app.get("/papers", response_model=list[Paper])
def list_papers():
    return store.list_papers()


@app.get("/papers/{paper_id}", response_model=Paper)
def get_paper(paper_id: str):
    return papers.get(paper_id)


@app.patch("/papers/{paper_id}", response_model=Paper)
def update_paper(paper_id: str, patch: PaperUpdate):
    return papers.update(paper_id, patch)


@app.get("/papers/{paper_id}/pdf")
def get_pdf(paper_id: str):
    return FileResponse(papers.pdf_path(paper_id), media_type="application/pdf")


@app.post("/papers/{paper_id}/chat", response_model=ChatResponse)
def chat_with_paper(paper_id: str, req: ChatRequest):
    return chat.answer(paper_id, req.question.strip())


@app.get("/papers/{paper_id}/insights", response_model=InsightsResponse)
def paper_insights(paper_id: str, refresh: bool = False):
    return insights.get(paper_id, refresh)


@app.get("/papers/{paper_id}/citations", response_model=CitationResponse)
def paper_citations(paper_id: str):
    return citations.build(papers.get(paper_id))


@app.get("/search", response_model=SearchResponse)
def search_papers(q: str, limit: int = 10):
    return search.search(q, limit)
