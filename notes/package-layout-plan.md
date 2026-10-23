# Package layout plan (Story 1.9)

Status: 1.9.1 Study in progress. Only the vector DB domain is decided so far.

## Baselines (tracked-file reference counts, 2026-10-23)
document_loaders 27, vector_db_adapters 25, chunking_strategies 21,
vector_store_adapters 19, llm_providers 17, embedding_providers 18,
eai.loaders 12, generation_providers 11.
(The Story figures were slightly lower; the difference is notes added after
they were taken. All matches are git-tracked files.)

## Current layout (src/eai/)
12 top-level modules plus 7 subpackages:
- modules: chunking, document_loaders, embeddings, hybrid_retrieval,
  keyword_search, llm_providers, prompts, rag_pipeline, registrations,
  reranking, settings, vector_db_adapters
- subpackages: chunking_strategies, embedding_providers, evaluation,
  generation_providers, loaders, scripts, vector_store_adapters

## Decision: vector DB is ONE domain
vector_db_adapters.py is the base and registry; vector_store_adapters/ holds
only the Chroma, pgvector and Qdrant implementations that import that base.
vector_db/__init__.py stays empty (avoids a circular import).

## Old-to-new path table
| Old | New |
|---|---|
| eai.vector_db_adapters | eai.vector_db.base |
| eai.vector_store_adapters | eai.vector_db.adapters |
| eai.vector_store_adapters.chroma | eai.vector_db.adapters.chroma |
| eai.vector_store_adapters.pgvector | eai.vector_db.adapters.pgvector |
| eai.vector_store_adapters.qdrant | eai.vector_db.adapters.qdrant |

| eai.chunking | eai.chunking.base |
| eai.chunking_strategies | eai.chunking.strategies |
| eai.embeddings | eai.embeddings.base |
| eai.embedding_providers | eai.embeddings.providers |
| eai.document_loaders | eai.loaders.base |
| eai.loaders (docx, markdown, pdf, text) | eai.loaders.formats (same submodules) |
| eai.llm_providers | eai.llm.base |
| eai.generation_providers | eai.llm.providers |

## Plugin domain rules
- Each domain: `<domain>/__init__.py` (empty), `<domain>/base.py`, and one plugin subpackage whose `__init__.py` holds the registration imports.
- llm_providers.py and generation_providers/ are one domain (base + Ollama implementation), so 1.9.3 is four commits: loaders, chunking, embeddings, llm.
- document_loaders.py moves whole to loaders/base.py. It mixes the loader registry with ingestion helpers (load_documents, IngestionResult, infer_doc_type); splitting them is an optional follow-up, not part of this Story.
- Stale paths in plugin __init__ docstrings (src/chunking_strategies/..., document_loader.py) are fixed during 1.9.3.


## Flat modules (1.9.4)
Stay at top level (core, many importers): settings (32 files), registrations (17), rag_pipeline (14; `python -m eai.rag_pipeline` in Makefile).
scripts/ and evaluation/ are already subpackages; Makefile `python -m eai.scripts.*` paths do not change.
Grouped (each imported only by rag_pipeline in src):
| Old | New |
|---|---|
| eai.hybrid_retrieval | eai.retrieval.hybrid |
| eai.keyword_search | eai.retrieval.keyword |
| eai.reranking | eai.retrieval.reranking |
| eai.prompts | eai.llm.prompts |
retrieval/__init__.py stays empty.
registrations.py imports every plugin package, so each 1.9.3 move must update it.

## Risks and findings
- No references to old module names in config.yml, Makefile, Dockerfile, compose files, CI, pyproject.toml or .env.example.
- No importlib/import_module/__import__ in src: plugin registration is by plain imports, so import updates catch every reference.
- Notebooks needing import updates: 03_multi_format_ingestion_exploration, 04_retrieval_generation_eval, 05_advanced_chunking_hybrid_search, 06_rag_evaluation.
- Circular-import risk: domain `__init__.py` files stay empty; only plugin subpackage `__init__.py` files import implementations.
- Docs and notes mention old names in many files (counts above); the 1.9.5 grep covers them.
