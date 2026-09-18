# RAG v1 — Document Ingestion Pipeline

> Story 1.3 (Phase 1 / Sprint 4). Extends the `.txt`-only ingestion path from
> Story 1.4's `document_loader.py` to handle PDF, DOCX, and Markdown, following
> the same self-registering plugin pattern established in 1.2.3
> (`ChunkingStrategy`/`EmbeddingProvider` ABCs + `@register_*`).

## Resources (1.3.1 Study)

| # | Resource | Takeaway |
|---|----------|----------|
| 1 | [LangChain document loader integrations — overview](https://docs.langchain.com/oss/python/integrations/document_loaders) | Every loader returns the same `Document` shape (`page_content`, `metadata`, `id`) and implements a shared `load()`/`lazy_load()` interface — this is the contract our new `DocumentLoader` ABC / `@register_loader` plugins need to match. |
| 2 | [PyPDFLoader](https://python.langchain.com/docs/integrations/document_loaders/pypdfloader) | Chunks by page by default; metadata includes `page`, `page_label`, `total_pages`, `source`. Alternatives exist (PyMuPDF, PDFMiner, OCR-capable loaders, or `unstructured` — see #5) for scanned/complex PDFs — PyPDFLoader is the simple default, good enough for v1. |
| 3 | [Docx2txtLoader (Microsoft Word)](https://docs.langchain.com/oss/python/integrations/document_loaders/microsoft_word) | Two options: `Docx2txtLoader` (simple, fast, single `Document` per file, metadata is just `source`) vs `UnstructuredWordDocumentLoader` (richer element-level output, needs `unstructured` + system deps). Docx2txtLoader is the lighter default for v1. |
| 4 | [UnstructuredMarkdownLoader](https://docs.langchain.com/oss/python/integrations/document_loaders/unstructured_markdown) | `mode="single"` returns one `Document`; `mode="elements"` splits into structural pieces (Title, NarrativeText, ListItem) with richer metadata (`category`, `category_depth`). Elements mode is a structure-aware alternative to our existing `RecursiveCharacterTextSplitter` chunking — worth a note, not adopting yet. |
| 5 | [Unstructured library — overview](https://docs.unstructured.io/open-source/introduction/overview) · [Partitioning](https://docs.unstructured.io/open-source/core-functionality/partitioning) | `unstructured`'s `partition()` auto-detects file type (via `libmagic`, falling back to extension) and routes to the right partition function across ~20 formats from one call — the architectural alternative to hand-picking a loader per format. Also notes real limits of the open-source lib vs the paid API: no incremental loading, no image extraction, you manage your own system deps (Poppler/Tesseract). |
| 6 | [`index()` — LangChain indexing API reference](https://reference.langchain.com/python/langchain-core/indexing/api/index) · [`RecordManager`](https://reference.langchain.com/python/langchain-core/indexing/base/RecordManager) | LangChain's own `RecordManager` + `index()` solve the same problem our `reconcile_source_chunks()` (built in 1.2.4) already solves by hand: hash document content+metadata, track writes, and clean up. Three cleanup modes — `incremental` (dedupes, cleans mutated/deleted source docs continuously, no full-dataset delete), `full` (also removes docs whose source disappeared entirely, but only at the end), `scoped_full` (like full but doesn't need the whole dataset in memory/one batch). |

> Link-check note (2026-09-18): LangChain restructured its docs site — the old `python.langchain.com/docs/how_to/*` conceptual guides (including the PDF-loader-options and Markdown-loading how-tos, and the indexing how-to) now redirect to a generic overview page and no longer have real content. `docs.langchain.com/oss/python/integrations/document_loaders/pypdfloader` was removed outright (PyPDFLoader isn't listed under the current PDF-loaders category on that site at all) — the older `python.langchain.com/docs/integrations/document_loaders/pypdfloader` page still works and is used above instead. All links in this table were verified live as of this date.

## Decision — loader approach for 1.3.2/1.3.3

**Going with per-format LangChain loaders** (`PyPDFLoader`, `Docx2txtLoader`, `UnstructuredMarkdownLoader`, plus the existing `TextLoader`), not `unstructured`'s single `partition()` entry point, for v1.

Reasoning:
- Matches the plugin pattern already used for chunking/embeddings/vector-DB adapters — one small loader module per format, explicit registration, easy to reason about and test in isolation.
- Keeps the dependency footprint small per-format (`pypdf`, `docx2txt`) instead of pulling in `unstructured`'s heavier dependency tree (and its system-level deps like `libmagic`/`poppler`) for every format up front.
- `unstructured` remains a documented fallback/upgrade path later — e.g. if OCR or table-structure extraction becomes a real need, or if a new format shows up that doesn't have a clean dedicated LangChain loader. Worth revisiting then rather than now.

## Comparison — `reconcile_source_chunks()` vs LangChain's `index()`

Our `reconcile_source_chunks(adapter, source_id, new_chunks)` (1.2.4) already does the core thing LangChain's `index()` does: diff old vs new chunk IDs for a given source, delete orphans, upsert the rest — this is functionally closest to their `incremental` cleanup mode (continuous cleanup, scoped to sources actually seen).

Differences worth noting, not necessarily fixing:
- LangChain hashes **content + metadata** per document via a `RecordManager`, with a `write_time` per hash — a generic, reusable layer independent of any specific vector store. Ours is chunk-ID-based (content-hash IDs since 1.2.3) and lives inside each `VectorDBAdapter` directly — less abstraction, but we don't need a separate record-manager store since our three adapters (Chroma/Qdrant/pgvector) can each answer "which chunk IDs exist for this source" directly.
- LangChain's `full`/`scoped_full` modes handle the case where an entire **source file disappears** from the dataset — deleting all of its derived chunks even though it was never explicitly told "delete this source." Our pipeline currently only reconciles files it's told to re-ingest; a source file that's deleted from disk without being explicitly processed would leave orphaned chunks. **Worth a follow-up**: either detect deleted source files during a full ingestion run (scoped_full-style) or explicitly document this as a known limitation for v1.
- Conclusion for v1: keep `reconcile_source_chunks()` as-is (it's simpler and fits our three-adapter setup fine), but track the deleted-source-file gap as a known limitation to close in Test/Review (1.3.5/1.3.6) rather than treating LangChain's API as something to migrate to.
