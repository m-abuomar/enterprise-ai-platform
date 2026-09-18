# Enterprise AI Platform - Architecture Notes

This document describes the retrieval-augmented generation pipeline used by the enterprise AI platform. The pipeline loads source documents, splits them into chunks, generates embeddings, and stores the results in a vector database for later retrieval.

Three vector database backends are supported: Chroma, Qdrant, and pgvector. Chroma is the production default. Each backend is accessed through a shared adapter interface, so swapping backends requires no changes to the rest of the pipeline.

Chunking strategy and embedding provider are both configurable at runtime via config.yml, rather than hardcoded, following the same self-registering plugin pattern used throughout the platform.

## Adapters

- ChromaAdapter
- QdrantAdapter
- PgvectorAdapter
