"""
Knowledge graph — Phase 6, layer 1.

A minimal, dependency-free graph over papers and the entities they mention
(methods, techniques, concepts), built with keyword-vocabulary matching rather
than a trained NER model — this sandbox has no network access to download one.
Nodes/edges are plain Python objects; the `KnowledgeGraph.papers_for_entity()` /
`.related_entities()` interface is what a Neo4j-backed version (per
requirements.txt's Phase 6 entry) would need to preserve.

Entity extraction is deliberately conservative: it only recognizes terms from a
known ML/NLP vocabulary list, rather than freely extracting arbitrary noun
phrases. A wrong entity silently corrupts every downstream graph query, so this
favors precision over recall — a small, curated vocabulary that's reliably
correct beats a larger one that's frequently wrong.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from storage.metadata_store import MetadataStore

_ENTITY_VOCAB = [
    "sparse attention", "knowledge distillation", "quantization", "lora",
    "low-rank adaptation", "pruning", "mixture of experts", "kv cache",
    "flash attention", "cross-encoder", "reranking",
    "retrieval augmented generation", "transformer", "self-attention",
    "fine-tuning", "teacher-student", "feature alignment",
    "soft label matching", "model compression", "ablation",
]

_ENTITY_RE = re.compile(
    "|".join(re.escape(t) for t in sorted(_ENTITY_VOCAB, key=len, reverse=True)),
    re.IGNORECASE,
)


@dataclass
class KnowledgeGraph:
    paper_titles: dict[str, str] = field(default_factory=dict)
    entity_papers: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    paper_entities: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))

    @classmethod
    def build(cls, store: MetadataStore) -> "KnowledgeGraph":
        kg = cls()
        for paper in store.list_papers():
            kg.paper_titles[paper["paper_id"]] = paper["title"]

        for chunk in store.get_all_chunks():
            for match in _ENTITY_RE.finditer(chunk.text):
                entity = match.group(0).lower()
                kg.entity_papers[entity].add(chunk.paper_id)
                kg.paper_entities[chunk.paper_id].add(entity)

        # titles are short, high-signal text — worth scanning on their own too
        for paper_id, title in kg.paper_titles.items():
            for match in _ENTITY_RE.finditer(title):
                entity = match.group(0).lower()
                kg.entity_papers[entity].add(paper_id)
                kg.paper_entities[paper_id].add(entity)

        return kg

    def entities(self) -> list[str]:
        return sorted(self.entity_papers.keys())

    def papers_for_entity(self, entity: str) -> list[str]:
        return sorted(self.entity_papers.get(entity.lower(), set()))

    def entities_for_paper(self, paper_id: str) -> list[str]:
        return sorted(self.paper_entities.get(paper_id, set()))

    def related_entities(self, entity: str) -> list[str]:
        """One-hop traversal: entity -> papers that mention it -> those papers'
        other entities. This is the actual 'graph reasoning' operation — finding
        what else is connected to a concept via shared papers."""
        entity = entity.lower()
        related: set[str] = set()
        for paper_id in self.entity_papers.get(entity, set()):
            related |= self.paper_entities.get(paper_id, set())
        related.discard(entity)
        return sorted(related)

    def to_dict(self) -> dict:
        return {
            "paper_titles": self.paper_titles,
            "entity_papers": {k: sorted(v) for k, v in self.entity_papers.items()},
        }
