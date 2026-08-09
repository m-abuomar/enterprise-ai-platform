# RAG Stack Overview

## What each library owns
- **LangChain**: chains, prompt templates, orchestration glue between components
- **LlamaIndex**: data ingestion/indexing — Documents, Nodes, Index, Query Engine
- **sentence-transformers**: embedding generation (via Hugging Face models)

## How they'll fit together for the capstone
Documents loaded → chunked → embedded (sentence-transformers) → stored in a
vector DB → retrieved at query time → assembled into a prompt (LangChain) →
sent to the LLM.

## Gotchas found
- (fill in as you hit them — e.g. version mismatches, model download size/time)