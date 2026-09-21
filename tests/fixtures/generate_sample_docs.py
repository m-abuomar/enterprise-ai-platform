"""One-off generator for Story 1.3 multi-format ingestion fixtures.
Not part of the production package — run manually, not imported anywhere.

Output feeds:
  - notebooks/03_multi_format_ingestion_exploration.ipynb (1.3.2)
  - tests/loaders/ unit tests + live end-to-end ingestion test (1.3.5)
"""

from pathlib import Path

from docx import Document
from fpdf import FPDF

OUT_DIR = Path(__file__).parent / "sample_docs"
OUT_DIR.mkdir(exist_ok=True)

CONTENT_TITLE = "Enterprise AI Platform - Architecture Notes"
CONTENT_PARAGRAPHS = [
    "This document describes the retrieval-augmented generation pipeline used "
    "by the enterprise AI platform. The pipeline loads source documents, splits "
    "them into chunks, generates embeddings, and stores the results in a vector "
    "database for later retrieval.",
    "Three vector database backends are supported: Chroma, Qdrant, and pgvector. "
    "Chroma is the production default. Each backend is accessed through a shared "
    "adapter interface, so swapping backends requires no changes to the rest of "
    "the pipeline.",
    "Chunking strategy and embedding provider are both configurable at runtime "
    "via config.yml, rather than hardcoded, following the same self-registering "
    "plugin pattern used throughout the platform.",
]


# ---- PDF ----
def make_pdf():
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.multi_cell(0, 10, CONTENT_TITLE)
    pdf.ln(4)
    pdf.set_font("Helvetica", size=11)
    for para in CONTENT_PARAGRAPHS:
        pdf.multi_cell(0, 7, para)
        pdf.ln(4)
    # force a second page to exercise PyPDFLoader's per-page metadata
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.multi_cell(0, 10, "Page 2 - Known Limitations")
    pdf.ln(4)
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(
        0,
        7,
        "Chroma's L2-based distance metric differs in scale from Qdrant/pgvector's "
        "cosine distance, which occasionally produces a different top-1 result on "
        "close-ranking queries, though rankings otherwise agree.",
    )
    pdf.output(str(OUT_DIR / "architecture.pdf"))


# ---- DOCX ----
def make_docx():
    doc = Document()
    doc.add_heading(CONTENT_TITLE, level=1)
    for para in CONTENT_PARAGRAPHS:
        doc.add_paragraph(para)
    doc.add_heading("Adapters", level=2)
    for item in ["ChromaAdapter", "QdrantAdapter", "PgvectorAdapter"]:
        doc.add_paragraph(item, style="List Bullet")
    doc.save(OUT_DIR / "design-notes.docx")


# ---- Markdown ----
def make_markdown():
    lines = [f"# {CONTENT_TITLE}", ""]
    for para in CONTENT_PARAGRAPHS:
        lines.append(para)
        lines.append("")
    lines += [
        "## Adapters",
        "",
        "- ChromaAdapter",
        "- QdrantAdapter",
        "- PgvectorAdapter",
        "",
    ]
    (OUT_DIR / "readme-sample.md").write_text("\n".join(lines), encoding="utf-8")


# ---- Plain text (control/baseline) ----
def make_txt():
    text = CONTENT_TITLE + "\n\n" + "\n\n".join(CONTENT_PARAGRAPHS) + "\n"
    (OUT_DIR / "existing.txt").write_text(text, encoding="utf-8")


# ---- Corrupted PDF (for error-isolation testing) ----
def make_corrupted_pdf():
    """Deliberately invalid PDF content — not a byte-level mutation of a
    real PDF (which could accidentally still parse), but bytes that
    look plausible at a glance (starts with a PDF-like header) while
    being structurally invalid, so PyPDFLoader/pypdf reliably raises
    rather than silently succeeding or failing unpredictably depending
    on library version tolerance."""
    (OUT_DIR / "corrupted.pdf").write_bytes(
        b"%PDF-1.4\n%this is not actually a valid PDF structure\ncorrupted content here"
    )


if __name__ == "__main__":
    make_pdf()
    make_docx()
    make_markdown()
    make_txt()
    make_corrupted_pdf()
    print(f"Sample docs written to {OUT_DIR.resolve()}")
