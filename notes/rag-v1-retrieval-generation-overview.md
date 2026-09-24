## Lab Notes — 1.4.2 (RAG v1: retrieval + generation, basic evaluation)

### Model selection
llama3.2 (2.0GB) selected for generation. qwen2.5:7b and mistral (4.4-4.7GB) excluded —
loading either crashed/disconnected WSL2 given 13.85GB total host RAM. A .wslconfig
memory override was attempted and reverted (16GB exceeds available RAM). Both models
subsequently uninstalled as unused.

### Retrieval-completeness finding
The oci-compute-shape known-answer query surfaced a genuine issue at low k: top-ranked
chunks were either corpus-self-reference pollution (notes/*-overview.md discussing the
limitation itself) or oci-compute.md's "shape considered and rejected" chunk
(VM.Standard.A1.Flex), not the chunk with the actual decision (VM.Standard.E2.1.Micro).
k=8 reliably surfaced the correct chunk and the model then answered correctly — but k=8
is a diagnostic finding, not a permanent config decision (impractical at eval-time cost).

Root cause: embedding-space topical overlap between oci-compute.md and notes/ files that
discuss this exact limitation in detail. Mitigation options ranked; top two (content
restructuring, metadata doc_type tagging + query-time filter) deferred to 1.4.4 Build.
File exclusion considered and declined (loses legitimate content). Re-chunking and
reranking considered and postponed (high cost / out of v1 scope respectively).

### Evaluation approach — RAGAS attempted, not adopted
Installed ragas + langchain-ollama, configured ChatOllama as a local judge (avoiding
RAGAS's OpenAI-default judge). Hit and resolved: a ragas==0.4.3 / langchain-community
version incompatibility (ragas unconditionally imports a module removed in
langchain-community>=0.4.2 — pinned to 0.4.1) and default-concurrency timeouts
(RunConfig max_workers=16 overwhelms a single local Ollama instance — needed
max_workers=1, timeout~900s).

Final result on a clean, correctly-answered query: 3 of 4 RAGAS metrics (faithfulness,
answer_relevancy, context_precision) failed outright with OutputParserException
("Invalid json output") after exhausting retries — llama3.2 cannot reliably produce the
structured JSON RAGAS's judge role requires. Only context_recall succeeded. Separately,
an earlier run on a deliberately polluted context misleadingly scored context_recall=1.0
despite the context not containing the answer — a reliability concern independent of the
parsing failures.

Decision: hand-rolled keyphrase-match harness adopted as the primary evaluation
mechanism for this project. RAGAS documented as attempted but not viable with a small
local judge model; revisit only if a larger/cloud-hosted judge becomes available.

### Status
Lab complete. Feeds 1.4.3 (Build): llama3.2 as the generation provider, keyphrase harness
as the eval mechanism. Feeds 1.4.4 (Build): corpus-pollution mitigation (content
restructuring + metadata tagging), final top_k decision pending that fix.