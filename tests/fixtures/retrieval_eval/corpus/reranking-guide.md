# Reranking guide

Vector search is fast but approximate: it ranks chunks by embedding distance, which can put a related chunk above the one that answers the question.

A cross-encoder reranker reads the question and each candidate together and scores how well the candidate answers it. It is slower than vector search, so it is applied only to the top candidates, and then the best few are kept.

Rerank a wide candidate list, for example 20, and keep the top 5. Reranking cannot recover a chunk that retrieval never returned.
