"""Chat with PDF: hybrid retrieval -> rerank -> evidence selection -> grounded LLM -> citation validation."""
from __future__ import annotations

from dataclasses import dataclass

from config import Settings
from generation.citation_verifier import verify_citations
from generation.llm import LLMClient
from generation.prompts import INSUFFICIENT_MESSAGE, SYSTEM_PROMPT, chat_prompt
from models import ChatResponse, EvidenceItem, RetrievalStats
from retrieval.hybrid import HybridRetriever
from retrieval.reranker import Reranker, select_evidence, sigmoid
from services.paper_service import PaperService


@dataclass
class EvidenceBundle:
    evidence: list[EvidenceItem]
    stats: RetrievalStats


class ChatService:
    def __init__(self, settings: Settings, papers: PaperService, retriever: HybridRetriever, reranker: Reranker, llm: LLMClient):
        self.settings = settings
        self.papers = papers
        self.retriever = retriever
        self.reranker = reranker
        self.llm = llm

    def gather_evidence(self, paper_id: str, query: str) -> EvidenceBundle:
        """The retrieval half of the pipeline, shared by chat and Paper Insights."""
        paper = self.papers.require_indexed(paper_id)
        self.papers.require_indexes_ready()
        store = self.papers.store

        retrieval = self.retriever.retrieve(query, store.rows_for_paper(paper_id))
        chunks = [store.chunk_at(c.row) for c in retrieval.candidates]
        logits = self.reranker.score(query, [c.text for c in chunks])
        selected = select_evidence(
            list(zip(chunks, logits)), self.settings.evidence_max, self.settings.min_rerank_score
        )
        evidence = [
            EvidenceItem(
                citation_id=i,
                chunk_id=chunk.chunk_id,
                paper_id=paper.id,
                title=paper.title,
                page=chunk.page_number,
                text=chunk.text,
                score=round(sigmoid(logit), 4),
                raw_score=round(logit, 3),
            )
            for i, (chunk, logit) in enumerate(selected, start=1)
        ]
        stats = RetrievalStats(
            semantic_hits=retrieval.semantic_hits,
            bm25_hits=retrieval.bm25_hits,
            fused_candidates=len(retrieval.candidates),
            reranked=len(chunks),
            selected=len(evidence),
            top_rerank_score=round(max(logits), 3) if logits else None,
        )
        return EvidenceBundle(evidence=evidence, stats=stats)

    def answer(self, paper_id: str, question: str) -> ChatResponse:
        bundle = self.gather_evidence(paper_id, question)
        if not bundle.evidence:
            return ChatResponse(
                status="insufficient_evidence",
                answer=INSUFFICIENT_MESSAGE,
                evidence=[],
                citations_used=[],
                removed_invalid_citations=[],
                unverified_statements=[],
                retrieval=bundle.stats,
            )
        title = bundle.evidence[0].title
        raw = self.llm.generate(SYSTEM_PROMPT, chat_prompt(question, title, bundle.evidence))
        result = verify_citations(raw, bundle.evidence, self.settings.citation_support_threshold)
        return ChatResponse(
            status=result.status,
            answer=result.text,
            evidence=bundle.evidence,
            citations_used=result.citations_used,
            removed_invalid_citations=result.removed_invalid,
            unverified_statements=result.unverified,
            retrieval=bundle.stats,
        )
