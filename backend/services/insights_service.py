"""Paper Insights: one grounded, cited section per topic, each with its own retrieval."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from config import Settings
from errors import LLMError, ResearchLensError
from generation.citation_verifier import verify_citations
from generation.llm import LLMClient
from generation.prompts import INSIGHT_SECTIONS, INSUFFICIENT_MESSAGE, SYSTEM_PROMPT, insight_prompt
from models import InsightSection, InsightsResponse
from services.chat_service import ChatService


class InsightsService:
    def __init__(self, settings: Settings, chat: ChatService, llm: LLMClient):
        self.settings = settings
        self.chat = chat
        self.llm = llm

    def get(self, paper_id: str, refresh: bool = False) -> InsightsResponse:
        store = self.chat.papers.store
        paper = self.chat.papers.require_indexed(paper_id)
        if not refresh:
            cached = store.load_insights(paper_id)
            if cached:
                return InsightsResponse(**cached)

        # Retrieval runs sequentially (the local models are not used from several threads);
        # only the network-bound LLM calls run in parallel.
        bundles = {key: self.chat.gather_evidence(paper_id, query) for key, _, query, _ in INSIGHT_SECTIONS}

        def build(spec) -> InsightSection:
            key, title, _, instruction = spec
            evidence = bundles[key].evidence
            if not evidence:
                return InsightSection(key=key, title=title, status="insufficient_evidence", text=INSUFFICIENT_MESSAGE)
            try:
                raw = self.llm.generate(SYSTEM_PROMPT, insight_prompt(title, instruction, paper.title, evidence), max_tokens=500)
            except ResearchLensError as exc:
                return InsightSection(key=key, title=title, status="error", text="", error=str(exc))
            v = verify_citations(raw, evidence, self.settings.citation_support_threshold)
            return InsightSection(
                key=key, title=title, status=v.status, text=v.text, evidence=evidence,
                citations_used=v.citations_used, unverified_statements=v.unverified,
            )

        with ThreadPoolExecutor(max_workers=3) as pool:
            sections = list(pool.map(build, INSIGHT_SECTIONS))

        if all(s.status == "error" for s in sections):
            raise LLMError(sections[0].error or "The LLM failed for every section.")

        response = InsightsResponse(
            paper_id=paper_id,
            sections=sections,
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        if not any(s.status == "error" for s in sections):  # never cache a partial failure
            store.save_insights(paper_id, response.model_dump())
        return response
