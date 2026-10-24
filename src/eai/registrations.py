"""Import this module once, anywhere, to register every plugin
(chunking strategies, embedding providers, LLM providers, document
loaders, vector DB adapters) via their @register_* decorators' import-time side effects.

Single source of truth for "did I remember all five registration
imports?" — every script/module that calls load_documents(),
get_chunking_strategy(), get_adapter(), etc. should import THIS module,
not the five individual registration packages separately. Eliminates
the recurring "forgot one registration import" bug class (hit at least
3 times across rag_pipeline.py, measure_chunking_and_batching.py, and
vector_db_comparison.py during Story 1.3)."""

import eai.chunking.strategies  # noqa: F401
import eai.embeddings.providers  # noqa: F401
import eai.generation_providers  # noqa: F401
import eai.loaders.formats  # noqa: F401
import eai.vector_db.adapters  # noqa: F401
