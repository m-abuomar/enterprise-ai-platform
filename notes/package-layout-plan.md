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

(Other domains and the flat modules are added in the next steps.)
