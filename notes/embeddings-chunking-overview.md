# Embeddings & Chunking Strategies — Overview

## Summary
<!-- 1.2.6: 2-3 sentence summary of what was built and the key takeaway, once Story 1.2 is complete -->
_TBD — filled in during 1.2.6 (Review)._

## Concepts

### Embeddings
- An embedding is a dense vector representation of text — semantically similar text maps to nearby vectors
- Similarity metrics: cosine vs L2 (Euclidean) vs dot product
  - Note: Story 1.1.5 found a real Chroma-vs-Qdrant/pgvector ranking difference traced to L2 vs cosine — worth cross-referencing that finding once revisited in 1.2.5 testing

### Chunking strategies
- **Fixed-size (character) chunking** — simplest, splits on raw character count + separator, ignores document structure
- **Token-based chunking** — splits by token count (via `tiktoken`), more accurate for LLM context-window budgeting than raw character counts
- **Recursive/structure-aware chunking** — tries structural separators first (paragraphs → sentences → words), falls back gracefully; generally the best default (LangChain's `RecursiveCharacterTextSplitter`)
- **Semantic chunking** — embedding-based breakpoints, splits where meaning shifts rather than at fixed sizes
- **Sliding-window overlap** — adjacent chunks share a few sentences/tokens so context isn't lost at chunk boundaries; typical starting point is ~10-20% of chunk size

## Model comparison

| Model | Library | Dimensions | Notes |
|---|---|---|---|
| `nomic-embed-text` | Ollama | 768 | 137M params, F16 quant, 274 MB, 2048 context length. Confirmed working locally via Ollama. |
| `all-MiniLM-L6-v2` | sentence-transformers | 384 | **Currently in production use** (`src/vector_store.py` via `document_loader.py`'s `get_embedding_model()`) |
| `llama3.1` | Ollama | 4096 | Already pulled locally (Story 2/3) — completion/tools model, not embedding-capable; embedding_length shown by Ollama refers to internal architecture, not usable for embedding calls |

## Resources log

| Resource | Link | Takeaway |
|---|---|---|
| Ollama `OllamaEmbeddings` reference | https://reference.langchain.com/python/langchain-ollama/embeddings/OllamaEmbeddings | Confirmed the `ollama pull` → embed workflow; ended up using the raw `ollama` client directly instead |
| Ollama model library | https://ollama.com/library | Source for `nomic-embed-text` and other pullable embedding models |
| MTEB Leaderboard | https://huggingface.co/spaces/mteb/leaderboard | Filter to Retrieval task specifically — that's what matters for RAG, not overall average |
| LangChain Text Splitters docs | https://docs.langchain.com/oss/python/integrations/splitters/index | Reference for `RecursiveCharacterTextSplitter`, `CharacterTextSplitter`, `TokenTextSplitter` |
| "Breaking up is hard to do" (Pinecone/Stack Overflow) | https://stackoverflow.blog/2024/06/06/breaking-up-is-hard-to-do-chunking-in-rag-applications | Chunk size directly trades off embedding specificity vs context loss |
| Greg Kamradt — 5 Levels of Text Splitting (video) | https://youtu.be/8OJC21T2SL4 | Standard walkthrough: character → recursive → document-specific → semantic → agentic chunking |
| ChunkViz | https://github.com/gkamradt/ChunkViz | Visual intuition-builder for chunk_size/overlap before writing code |

## Setup

**Environment (1.2.2):**
- `nomic-embed-text` pulled via Ollama (274 MB), confirmed live via `/api/embeddings`
- Output dimensionality: 768 (confirmed both via raw API response and Ollama's own `/api/tags` metadata: `"embedding_length":768`)
- Added to venv + `requirements.txt`: `langchain-text-splitters==1.1.2`, `tiktoken==0.13.0`, `ollama==0.6.2` — no stale-pin issues this time, versions consistent with existing `langchain` family already installed
- New notebook: `notebooks/02_embeddings_chunking_exploration.ipynb`

**Chunking comparison (real content, notebook step 3):**
```
Character (separator="\n\n", chunk_size=500, overlap=50): 21 chunks
  — hit a "Created a chunk of size 701, which is longer than the
  specified 500" warning, because a paragraph in the source text had
  no \n\n to split on and CharacterTextSplitter has no fallback
Recursive (chunk_size=500, overlap=50): 22 chunks — no warnings,
  falls back through smaller separators (paragraph → sentence → word)
  when the primary separator isn't present
Token (chunk_size=200, overlap=20): 16 chunks
All 22 recursive-split chunks embedded successfully at 768 dims —
  confirms the embedding call path works across a real batch, not
  just the single-chunk smoke test
```
Takeaway: `CharacterTextSplitter`'s single-separator limitation is a concrete, observed reason (not just theoretical) to prefer `RecursiveCharacterTextSplitter` as the default strategy going into 1.2.3.

**Gotcha — Jupyter kernel couldn't resolve `localhost` for Ollama:**
```
Jupyter kernel (VS Code) couldn't resolve `localhost` for Ollama's API,
even though `curl http://localhost:11434` worked fine from the terminal
and the kernel confirmed the correct .venv interpreter (sys.executable
matched `which python` exactly). Fix: use
`ollama.Client(host="http://127.0.0.1:11434")` explicitly instead of
the default client. Likely a WSL2/kernel network-namespace quirk —
worth using the explicit host consistently in src/embeddings.py later
(1.2.3) rather than relying on the implicit default client.
```

**Dimensionality mismatch (flagged, not fixed — see 1.2.3):**
```
Current production pipeline (src/vector_store.py via document_loader.py's
get_embedding_model()) uses sentence-transformers/all-MiniLM-L6-v2 → 384-dim
embeddings, lazily loaded into a module-level global (_embedding_model).

This sub-task validated Ollama's nomic-embed-text → 768-dim embeddings,
via an explicit ollama.Client(host="http://127.0.0.1:11434") (see kernel
localhost gotcha above).

These are NOT interchangeable — different libraries, different dimension
counts. Existing Chroma collections were indexed at 384 dims; switching
to nomic-embed-text without re-indexing would break retrieval entirely
(dimension mismatch on query).

Decision deferred to 1.2.3 (Build): either
  (a) keep sentence-transformers/all-MiniLM-L6-v2 as the production model
      and treat nomic-embed-text as a comparison-only option, or
  (b) migrate to nomic-embed-text (requires full re-index of existing
      Chroma/Qdrant/pgvector collections), or
  (c) support both behind a common embeddings.py interface, config-selectable
Leaning toward (a) or (c) — (b) has real re-indexing cost for no clearly
established quality gain yet.

Also worth reconciling in 1.2.3: get_embedding_model()'s lazy-loaded
module-level global is itself the kind of implicit global state the new
embeddings.py is meant to move away from.
```

## Implementation
<!-- 1.2.3/1.2.4: src/chunking.py, src/embeddings.py design notes -->
_TBD — filled in during 1.2.3/1.2.4 (Build)._

## Decisions
<!-- running log of decisions made and why, across all sub-tasks -->
_TBD — first real decision (embedding model choice: (a)/(b)/(c) above) pending in 1.2.3._

## Test results
<!-- 1.2.5: retrieval-quality comparison, batching performance numbers -->
_TBD — filled in during 1.2.5 (Test)._

## Known limitations
- Dimensionality mismatch between production (`all-MiniLM-L6-v2`, 384-dim) and the Ollama path validated in this sub-task (`nomic-embed-text`, 768-dim) — see Setup section above. Unresolved until 1.2.3.
- `CharacterTextSplitter` produces oversized chunks (no fallback separator) when the source text lacks the configured separator — informs preferring `RecursiveCharacterTextSplitter` as default in 1.2.3.

## Status
**In Progress** — Story 1.2.2 (Lab) complete, starting 1.2.3 (Build)
