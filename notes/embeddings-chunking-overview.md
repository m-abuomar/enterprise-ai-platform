# Embeddings & Chunking Strategies — Overview

## Summary
<!-- 1.2.6: 2-3 sentence summary of what was built and the key takeaway, once Story 1.2 is complete -->
_TBD — filled in during 1.2.6 (Review)._

## Concepts
<!-- 1.2.1: capture as you study -->

### Embeddings
- What an embedding is (dense vector representation of text)
- How similarity is measured — cosine vs L2 (Euclidean) vs dot product
  - Note: Story 1.1.5 found a real Chroma-vs-Qdrant/pgvector ranking difference traced to L2 vs cosine — worth re-reading that finding here once revisited
- (add notes as you go)

### Chunking strategies
- Fixed-size (character/token) chunking
- Sentence/paragraph-based chunking
- Recursive/structure-aware chunking (e.g. LangChain's `RecursiveCharacterTextSplitter`)
- Semantic chunking (embedding-based breakpoints)
- Sliding-window overlap — why overlap matters, typical starting points
- (add notes as you go)

## Model comparison
<!-- 1.2.1/1.2.2: fill in as models are evaluated -->

| Model | Dimensions | Context window | Notes |
|---|---|---|---|
| | | | |
| | | | |

## Resources log
<!-- 1.2.1: link + one-line takeaway per resource used -->

| Resource | Link | Takeaway |
|---|---|---|
| Ollama `OllamaEmbeddings` reference | https://reference.langchain.com/python/langchain-ollama/embeddings/OllamaEmbeddings | |
| Ollama model library | https://ollama.com/library | |
| MTEB Leaderboard | https://huggingface.co/spaces/mteb/leaderboard | |
| LangChain Text Splitters docs | https://docs.langchain.com/oss/python/integrations/splitters/index | |
| "Breaking up is hard to do" (Pinecone/Stack Overflow) | https://stackoverflow.blog/2024/06/06/breaking-up-is-hard-to-do-chunking-in-rag-applications | |
| Greg Kamradt — 5 Levels of Text Splitting (video) | https://youtu.be/8OJC21T2SL4 | |
| ChunkViz | https://github.com/gkamradt/ChunkViz | |

## Setup
<!-- 1.2.2: environment/tooling setup notes -->
_TBD — filled in during 1.2.2 (Lab)._

## Implementation
<!-- 1.2.3/1.2.4: src/chunking.py, src/embeddings.py design notes -->
_TBD — filled in during 1.2.3/1.2.4 (Build)._

## Decisions
<!-- running log of decisions made and why, across all sub-tasks -->
_TBD._

## Test results
<!-- 1.2.5: retrieval-quality comparison, batching performance numbers -->
_TBD — filled in during 1.2.5 (Test)._

## Known limitations
<!-- running log — carry forward anything deferred -->
_TBD._

## Status
<!-- 1.2.6: flip to Complete when Story 1.2 closes out -->
**In Progress** — Story 1.2.1 (Study)
