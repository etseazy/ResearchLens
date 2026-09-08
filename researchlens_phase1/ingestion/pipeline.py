"""
Ingestion pipeline: orchestrates the phase 1 modules end to end.

    PDF -> ParsedDocument -> (metadata, sections, tables) -> chunks -> Paper record

The output of this pipeline (a Paper, serialized to JSON) is the single artifact
every later phase depends on. Phase 2 indexes it; Phase 3+ retrieves from it;
Phase 5 cites back into it. Getting this record right is the actual foundation of
the whole system.
"""

from __future__ import annotations

import json
import os

from .chunker import StructureAwareChunker
from .metadata import MetadataExtractor
from .models import Paper, make_id
from .parser import PDFParser
from .sections import SectionDetector
from .tables import TableExtractor

DEFAULT_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output", "papers")


class IngestionPipeline:
    def __init__(self, output_dir: str | None = None):
        self.parser = PDFParser()
        self.metadata_extractor = MetadataExtractor()
        self.section_detector = SectionDetector()
        self.table_extractor = TableExtractor()
        self.chunker = StructureAwareChunker()
        self.output_dir = output_dir or DEFAULT_OUTPUT_DIR

    def run(self, pdf_path: str) -> Paper:
        doc = self.parser.parse(pdf_path)

        title, authors = self.metadata_extractor.extract(doc)
        paper_id = make_id(os.path.basename(pdf_path), title)

        boundaries = self.section_detector.detect(doc)
        sections = self.chunker.build_sections(doc, boundaries, paper_id)
        tables = self.table_extractor.extract(pdf_path, paper_id)

        paper = Paper(
            paper_id=paper_id,
            source_file=os.path.basename(pdf_path),
            title=title,
            authors=authors,
            num_pages=doc.num_pages,
            sections=sections,
            tables=tables,
        )
        return paper

    def run_and_save(self, pdf_path: str) -> str:
        paper = self.run(pdf_path)
        os.makedirs(self.output_dir, exist_ok=True)
        out_path = os.path.join(self.output_dir, f"{paper.paper_id}.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(paper.to_dict(), f, indent=2, ensure_ascii=False)
        return out_path
