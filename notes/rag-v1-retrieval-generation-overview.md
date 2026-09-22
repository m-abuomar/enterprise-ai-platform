## Study Notes — 1.4.1 (RAG v1: retrieval + generation, basic evaluation)

### Retrieval strategy
- Retriever v1 stays plain top-k similarity via the existing VectorDBAdapter — no MMR, no
  hybrid/keyword search, no reranking for this Story.
- MMR (LangChain SearchType.mmr) noted as the natural next step if retrieved chunks turn out
  redundant in practice — controlled by fetch_k (candidate pool size) and lambda (0 = max
  diversity, 1 = max relevance). Deferred deliberately, same reasoning as unstructured.partition()
  being deferred in 1.3.1: smaller footprint, matches current plugin-pattern scope.
- Since VectorDBAdapter wraps native Chroma/Qdrant/pgvector clients directly (not LangChain's
  retriever abstraction), LangChain retriever docs are read as *concept* reference only — not an
  interface being adopted.

### Generation
- Ollama Python client (same one used in Story 2's llm_first_call.py) is the natural fit for the
  new eai/llm_providers.py swap point — no new dependency needed, consistent with the project's
  existing generation path.
- LangChain's ChatOllama considered and declined for v1 — would add a dependency and an
  abstraction layer with no current benefit, since we're not using LangChain's retriever/chain
  machinery elsewhere in generation.

### Evaluation — RAGAS
- Walked through the RAGAS "Evaluate a simple RAG system" tutorial. Core metrics: faithfulness
  (does the answer use only retrieved context), answer relevancy (does it address the question),
  context precision, context recall.
- GOTCHA (carries into 1.4.2 decision): RAGAS's quickstart defaults to OpenAI for the judge model
  (OPENAI_API_KEY expected out of the box). It does support any LangChain-compatible LLM as judge,
  including ChatOllama, but that's a manual substitution, not the default path. This is the
  deciding factor for 1.4.2's RAGAS-vs-custom-harness call: adopting RAGAS as-is would introduce
  an external API dependency this project doesn't otherwise have (OCI/local-only posture so far).

### Prompt construction
- No single canonical doc — closer to a pattern than an API. Working pattern: system instructions
  + retrieved chunks tagged with normalized source filenames (per 1.3's source-normalization fix)
  + explicit citation instruction. RAGAS's "Evaluate a prompt" tutorial used as a worked example of
  a context-grounded, source-attributed prompt shape.

### Status
Study complete. Feeds into 1.4.2 lab decisions: Ollama model selection, RAGAS-vs-custom-harness
call (leaning custom/hybrid given the OpenAI-default gotcha above), and prompt template draft.