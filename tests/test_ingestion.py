"""
End-to-end smoke test for Phase 1.

Runs the full ingestion pipeline against the synthetic sample paper and asserts on
the things that actually matter for downstream phases: correct title/author
extraction, correct section names (no title/author/body-text false positives),
subsection tagging, and structured table extraction.

Run with:  python -m pytest tests/ -v      (if pytest is available)
or simply: python tests/test_ingestion.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingestion.pipeline import IngestionPipeline

SAMPLE_PDF = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "sample_data",
    "sample_paper.pdf",
)

EXPECTED_SECTIONS = [
    "Front Matter",
    "Abstract",
    "Introduction",
    "Related Work",
    "Method",
    "Experiments",
    "Limitations",
    "Conclusion",
    "References",
]


def test_ingestion_pipeline():
    assert os.path.exists(SAMPLE_PDF), (
        "Sample PDF not found — run `python sample_data/make_sample_paper.py` first."
    )

    pipeline = IngestionPipeline()
    paper = pipeline.run(SAMPLE_PDF)

    # --- metadata ---
    assert paper.title == "Sparse Attention for Efficient Transformer Inference"
    assert paper.authors == ["Ada Researcher", "Bo Scientist", "Chi Engineer"]

    # --- sections: correct set, correct order, no false-positive headings ---
    section_names = [s.name for s in paper.sections]
    assert section_names == EXPECTED_SECTIONS, section_names

    # --- chunks carry the metadata downstream phases depend on ---
    all_chunks = paper.all_chunks()
    assert len(all_chunks) > 0
    for c in all_chunks:
        assert c.paper_id == paper.paper_id
        assert c.section in EXPECTED_SECTIONS
        assert c.page >= 0
        assert c.text.strip() != ""

    # --- subsection tagging inside Method ---
    method_section = next(s for s in paper.sections if s.name == "Method")
    subsections = {c.subsection for c in method_section.chunks}
    assert "Sparse Attention Pattern" in subsections
    assert "Training Procedure" in subsections

    # --- table extracted as structured data, not flattened into a chunk ---
    assert len(paper.tables) == 1
    table = paper.tables[0]
    assert table.headers == ["Model", "Params", "Dataset", "Accuracy"]
    assert len(table.rows) == 3
    assert table.rows[0][0] == "Dense Attention"

    # --- no chunk should contain raw table cell fragments (table stayed separate) ---
    for c in all_chunks:
        assert "LongBench" not in c.text or c.section == "Experiments"

    print("All Phase 1 ingestion assertions passed.")
    print(f"  Title:     {paper.title}")
    print(f"  Authors:   {paper.authors}")
    print(f"  Sections:  {section_names}")
    print(f"  Chunks:    {len(all_chunks)}")
    print(f"  Tables:    {len(paper.tables)}")


if __name__ == "__main__":
    test_ingestion_pipeline()
