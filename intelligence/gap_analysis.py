"""
Research-gap analysis — Phase 6, layer 4.

Scans Limitations (and Future Work, where present) sections across the whole
collection, clusters them by shared vocabulary using TF-IDF + agglomerative
clustering (scikit-learn — already used by the Phase 2 embedder), and reports
each cluster as a recurring theme with the exact papers/chunks backing it. This
mirrors the project brief's research-gap feature directly: themes are only ever
reported with their supporting evidence, never invented from an LLM's general
sense of the field.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer

from storage.metadata_store import ChunkRecord, MetadataStore

_GAP_SECTIONS = {"Limitations", "Future Work"}


@dataclass
class GapCluster:
    theme_terms: list[str]
    chunks: list[ChunkRecord]
    paper_titles: list[str]


class ResearchGapAnalyzer:
    def __init__(self, store: MetadataStore):
        self.store = store

    def _gap_chunks(self) -> list[ChunkRecord]:
        return [c for c in self.store.get_all_chunks() if c.section in _GAP_SECTIONS]

    def analyze(self, n_clusters: int | None = None) -> list[GapCluster]:
        chunks = self._gap_chunks()
        if not chunks:
            return []
        if len(chunks) < 4:
            # too little data for clustering to mean anything — report as one
            # group explicitly rather than forcing a clustering that's noise
            return [
                GapCluster(
                    theme_terms=[],
                    chunks=chunks,
                    paper_titles=sorted({c.paper_title or c.paper_id for c in chunks}),
                )
            ]

        texts = [c.text for c in chunks]
        vectorizer = TfidfVectorizer(stop_words="english", max_features=500)
        tfidf = vectorizer.fit_transform(texts)

        k = min(n_clusters or max(2, len(chunks) // 3), len(chunks))
        clustering = AgglomerativeClustering(n_clusters=k, metric="cosine", linkage="average")
        labels = clustering.fit_predict(tfidf.toarray())

        terms = vectorizer.get_feature_names_out()
        tfidf_dense = tfidf.toarray()

        clusters = []
        for label in sorted(set(labels)):
            idx = [i for i, l in enumerate(labels) if l == label]
            cluster_chunks = [chunks[i] for i in idx]
            mean_tfidf = tfidf_dense[idx].mean(axis=0)
            top_idx = mean_tfidf.argsort()[::-1][:5]
            theme_terms = [terms[i] for i in top_idx if mean_tfidf[i] > 0]
            clusters.append(
                GapCluster(
                    theme_terms=theme_terms,
                    chunks=cluster_chunks,
                    paper_titles=sorted({c.paper_title or c.paper_id for c in cluster_chunks}),
                )
            )
        clusters.sort(key=lambda c: -len(c.chunks))
        return clusters
