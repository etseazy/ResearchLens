"""
Table extraction.

Tables carry some of the highest-value facts in a scientific paper (benchmark
numbers, hyperparameters, dataset stats) and are exactly what naive fixed-size
chunking destroys by flattening them into unstructured text. We extract them as
first-class structured objects (headers + rows) and keep them out of the prose
chunk stream entirely — retrieval and reasoning over tables is a Phase 2/5 concern,
but the structure has to be preserved here, at ingestion time, or it's lost for good.
"""

from __future__ import annotations

import pdfplumber

from .models import Table, make_id


class TableExtractor:
    def extract(self, path: str, paper_id: str) -> list[Table]:
        tables: list[Table] = []
        with pdfplumber.open(path) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                for t_idx, raw_table in enumerate(page.extract_tables()):
                    if not raw_table or len(raw_table) < 2:
                        continue
                    header = [c.strip() if c else "" for c in raw_table[0]]
                    rows = [
                        [c.strip() if c else "" for c in row]
                        for row in raw_table[1:]
                    ]
                    table_id = make_id(paper_id, "table", str(page_idx), str(t_idx))
                    tables.append(
                        Table(
                            table_id=table_id,
                            paper_id=paper_id,
                            page=page_idx,
                            caption=None,  # caption association is a refinement for later
                            headers=header,
                            rows=rows,
                        )
                    )
        return tables
