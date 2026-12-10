"""Academic paper search.

Search is implemented behind a small provider abstraction so a different
academic search API could be added later without touching the rest of the
app. The only provider today is Semantic Scholar.

Semantic Scholar's unauthenticated tier is a heavily shared, throttled pool.
Rather than quietly fall back to it, an unconfigured provider is reported to
the caller as "awaiting configuration" so the UI can say so plainly instead
of the feature seeming to work and then failing unpredictably.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod

import httpx

from config import Settings
from errors import BadRequestError, SearchError
from models import SearchResponse, SearchResult


class SearchProvider(ABC):
    name: str

    @property
    @abstractmethod
    def configured(self) -> bool: ...

    @abstractmethod
    def search(self, query: str, limit: int) -> list[SearchResult]: ...


class SemanticScholarProvider(SearchProvider):
    name = "semantic_scholar"
    API = "https://api.semanticscholar.org/graph/v1/paper/search"
    FIELDS = "title,authors,year,abstract,url,venue,externalIds,openAccessPdf"

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def configured(self) -> bool:
        return bool(self.settings.semantic_scholar_api_key)

    def search(self, query: str, limit: int) -> list[SearchResult]:
        headers = {"User-Agent": "ResearchLens/1.0", "x-api-key": self.settings.semantic_scholar_api_key}
        r = None
        for attempt in range(4):  # transient 429/5xx even on a keyed request; back off and retry
            try:
                r = httpx.get(
                    self.API,
                    params={"query": query, "limit": min(max(limit, 1), 25), "fields": self.FIELDS},
                    headers=headers,
                    timeout=20,
                )
            except httpx.HTTPError as exc:
                raise SearchError(f"Could not reach Semantic Scholar: {exc}") from exc
            if r.status_code not in (429, 500, 502, 503, 504) or attempt == 3:
                break
            time.sleep(1.5 * (attempt + 1))

        if r.status_code == 401 or r.status_code == 403:
            raise SearchError("Semantic Scholar rejected the configured API key. Check SEMANTIC_SCHOLAR_API_KEY.")
        if r.status_code == 429:
            raise SearchError("Semantic Scholar rate limit reached. Wait a moment and try again.")
        if r.status_code != 200:
            raise SearchError(f"Semantic Scholar returned HTTP {r.status_code}: {r.text[:200]}")

        results = []
        for item in r.json().get("data", []):
            oa = item.get("openAccessPdf") or {}
            ext = item.get("externalIds") or {}
            results.append(
                SearchResult(
                    source_id=item["paperId"],
                    title=item.get("title") or "Untitled",
                    authors=[a["name"] for a in item.get("authors", []) if a.get("name")],
                    year=str(item["year"]) if item.get("year") else None,
                    abstract=item.get("abstract"),
                    venue=item.get("venue") or None,
                    doi=ext.get("DOI"),
                    arxiv_id=ext.get("ArXiv"),
                    url=item.get("url"),
                    pdf_url=oa.get("url") or None,
                )
            )
        return results


class SearchService:
    def __init__(self, settings: Settings, provider: SearchProvider | None = None):
        self.provider = provider or SemanticScholarProvider(settings)

    def search(self, query: str, limit: int = 10) -> SearchResponse:
        query = query.strip()
        if len(query) < 2:
            raise BadRequestError("Enter at least two characters to search.")
        if not self.provider.configured:
            return SearchResponse(
                configured=False,
                provider=self.provider.name,
                message=(
                    "Search Papers is awaiting configuration: no SEMANTIC_SCHOLAR_API_KEY is set in backend/.env. "
                    "Request a free key at semanticscholar.org/product/api and add it there."
                ),
            )
        results = self.provider.search(query, limit)
        return SearchResponse(configured=True, provider=self.provider.name, results=results)
