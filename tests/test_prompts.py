# tests/test_prompts.py

from eai.llm.prompts import build_grounded_prompt


def test_build_grounded_prompt_includes_source_citations():
    prompt = build_grounded_prompt("q?", ["chunk text"], [{"source": "file.md"}])
    assert "[Source: file.md]" in prompt
    assert "chunk text" in prompt


# --- Characterization (1.9.7): pins today's exact prompt text, whitespace included. ---
# The prompt is part of what the golden-set evaluation measures, so any change to it must be
# deliberate. These tests must keep passing, unchanged, through the refactor and the config move.

EXPECTED_TWO_CHUNKS = (
    "You are answering questions using only the provided context.\n"
    "Cite the source filename for any claim you make. If the context doesn't\n"
    "contain the answer, say so — do not guess.\n"
    "\n"
    "Context:\n"
    "[Source: a.md]\nalpha text\n"
    "\n"
    "[Source: b.md]\nbeta text\n"
    "\n"
    "Question: What is alpha?\n"
    "Answer:"
)

EXPECTED_NO_CHUNKS = (
    "You are answering questions using only the provided context.\n"
    "Cite the source filename for any claim you make. If the context doesn't\n"
    "contain the answer, say so — do not guess.\n"
    "\n"
    "Context:\n"
    "\n"
    "\n"
    "Question: q?\n"
    "Answer:"
)


def test_prompt_text_is_pinned_exactly():
    metadatas = [{"source": "a.md", "chunk_index": 0}, {"source": "b.md", "chunk_index": 1}]
    prompt = build_grounded_prompt("What is alpha?", ["alpha text", "beta text"], metadatas)
    assert prompt == EXPECTED_TWO_CHUNKS


def test_prompt_text_with_no_chunks_is_pinned_exactly():
    assert build_grounded_prompt("q?", [], []) == EXPECTED_NO_CHUNKS
