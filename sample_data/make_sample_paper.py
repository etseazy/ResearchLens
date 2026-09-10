"""
Generates a synthetic scientific-paper-shaped PDF so Phase 1 can be tested end to
end without depending on external network access to a real paper corpus. Mimics
the layout signals the pipeline actually relies on: a large title, an author line,
numbered section/subsection headings, body paragraphs, and a results table.
"""

import os

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

OUT_PATH = os.path.join(os.path.dirname(__file__), "sample_paper.pdf")

TITLE = "Sparse Attention for Efficient Transformer Inference"
AUTHORS = "Ada Researcher, Bo Scientist, Chi Engineer"

BODY = {
    "Abstract": [
        "We study sparse attention mechanisms that reduce the quadratic cost of "
        "self-attention in transformer models. Our method achieves comparable "
        "accuracy to dense attention while reducing inference latency significantly."
    ],
    "1 Introduction": [
        "Transformer models have become the dominant architecture for sequence "
        "modeling tasks. However, the quadratic cost of self-attention with "
        "respect to sequence length limits scalability to long contexts.",
        "In this paper we propose a sparse attention mechanism that restricts "
        "which tokens attend to each other, substantially reducing computational "
        "cost with minimal accuracy loss.",
    ],
    "2 Related Work": [
        "Prior work has explored a range of strategies for reducing attention "
        "cost, including low-rank approximations, kernel methods, and fixed "
        "sparsity patterns. Our approach differs by learning the sparsity "
        "pattern jointly with the model.",
    ],
    "3 Method": [
        "Our method modifies the standard scaled dot-product attention to "
        "operate only over a learned subset of key-value pairs per query token.",
    ],
    "3.1 Sparse Attention Pattern": [
        "We partition the sequence into local blocks and allow each query to "
        "attend to its own block plus a small number of global tokens, "
        "reducing the effective attention cost from quadratic to near-linear.",
    ],
    "3.2 Training Procedure": [
        "The sparsity pattern is learned end to end using a differentiable "
        "top-k selection mechanism, avoiding the need for a separate "
        "pretraining stage.",
    ],
    "4 Experiments": [
        "We evaluate our method on standard long-context language modeling "
        "benchmarks and compare against dense attention and prior sparse "
        "attention baselines.",
    ],
    "4.1 Ablation Study": [
        "We ablate the block size and the number of global tokens to "
        "understand their individual contribution to the overall accuracy "
        "and speed trade-off.",
    ],
    "5 Limitations": [
        "Our method assumes a roughly uniform token importance distribution "
        "within local blocks, which may not hold for all tasks. Performance "
        "on retrieval-heavy tasks degrades more than on standard language "
        "modeling benchmarks.",
    ],
    "6 Conclusion": [
        "We presented a sparse attention mechanism that reduces the "
        "computational cost of transformer inference while maintaining "
        "competitive accuracy. Future work includes extending this approach "
        "to multi-modal architectures.",
    ],
}

TABLE_DATA = [
    ["Model", "Params", "Dataset", "Accuracy"],
    ["Dense Attention", "340M", "LongBench", "81.4"],
    ["Sparse Attention (ours)", "340M", "LongBench", "80.9"],
    ["Linear Attention", "340M", "LongBench", "76.2"],
]


def build():
    c = canvas.Canvas(OUT_PATH, pagesize=LETTER)
    width, height = LETTER
    margin = 1 * inch
    y = height - margin

    def newpage():
        nonlocal y
        c.showPage()
        y = height - margin

    # Title
    c.setFont("Helvetica-Bold", 18)
    c.drawString(margin, y, TITLE)
    y -= 26

    # Authors
    c.setFont("Helvetica", 11)
    c.drawString(margin, y, AUTHORS)
    y -= 30

    def draw_wrapped(text, font="Helvetica", size=10, leading=14, indent=0):
        nonlocal y
        c.setFont(font, size)
        max_width = width - 2 * margin - indent
        words = text.split()
        line = ""
        for w in words:
            trial = (line + " " + w).strip()
            if c.stringWidth(trial, font, size) > max_width:
                c.drawString(margin + indent, y, line)
                y -= leading
                if y < margin:
                    newpage()
                line = w
            else:
                line = trial
        if line:
            c.drawString(margin + indent, y, line)
            y -= leading
        y -= 6

    for heading, paragraphs in BODY.items():
        if y < margin + 60:
            newpage()
        is_subsection = "." in heading.split(" ")[0]
        c.setFont("Helvetica-Bold", 12 if not is_subsection else 11)
        c.drawString(margin, y, heading)
        y -= 18
        for para in paragraphs:
            draw_wrapped(para)
            if y < margin + 60:
                newpage()

        if heading == "4 Experiments":
            # draw the results table right after this section's intro paragraph
            if y < margin + 140:
                newpage()
            c.setFont("Helvetica-Bold", 10)
            c.drawString(margin, y, "Table 1: Accuracy comparison on LongBench")
            y -= 14

            col_w = 120
            row_h = 18
            n_rows = len(TABLE_DATA)
            n_cols = len(TABLE_DATA[0])
            table_top = y
            table_bottom = y - row_h * n_rows

            # grid lines (pdfplumber's table detector looks for ruled lines)
            for r in range(n_rows + 1):
                yy = table_top - r * row_h
                c.line(margin, yy, margin + col_w * n_cols, yy)
            for col in range(n_cols + 1):
                xx = margin + col * col_w
                c.line(xx, table_top, xx, table_bottom)

            c.setFont("Helvetica", 9)
            for r, row in enumerate(TABLE_DATA):
                cell_y = table_top - r * row_h - row_h + 5
                x = margin + 4
                for cell in row:
                    c.drawString(x, cell_y, str(cell))
                    x += col_w
            y = table_bottom - 14

    c.setFont("Helvetica-Bold", 12)
    c.drawString(margin, y, "References")
    y -= 18
    c.setFont("Helvetica", 9)
    for i in range(1, 4):
        draw_wrapped(f"[{i}] Some Author et al. A prior paper on attention mechanisms. 2019+{i}.", size=9, leading=12)

    c.save()
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    build()
