"""Tests for src/eai/llm/prompt.py: the grounded prompt and its settings."""

import pytest
from pydantic import ValidationError

from eai.llm.prompt import build_grounded_prompt, format_context
from eai.settings import DEFAULT_CONFIG_PATH, AppConfig, PromptConfig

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


def test_config_yml_prompt_matches_the_python_default():
    """config.yml spells the prompt out; it must equal the built-in default exactly, which also
    catches an encoding slip on the em dash or a trailing newline from the YAML block."""
    assert AppConfig.load(DEFAULT_CONFIG_PATH).llm.prompt == PromptConfig()


def test_custom_prompt_settings_replace_the_template_and_the_chunk_format():
    prompt = PromptConfig(
        template="Q={question}|C={context}",
        source_format="<{source}>{text}",
        context_separator=" ; ",
    )
    metadatas = [{"source": "a.md"}, {"source": "b.md"}]
    result = build_grounded_prompt("q?", ["one", "two"], metadatas, prompt)
    assert result == "Q=q?|C=<a.md>one ; <b.md>two"


def test_prompt_template_must_contain_both_placeholders():
    with pytest.raises(ValidationError, match=r"must contain \{context\}"):
        PromptConfig(template="Question: {question}")
    with pytest.raises(ValidationError, match=r"must contain \{question\}"):
        PromptConfig(template="Context: {context}")


def test_source_format_must_contain_both_placeholders():
    with pytest.raises(ValidationError, match=r"must contain \{text\}"):
        PromptConfig(source_format="[Source: {source}]")
    with pytest.raises(ValidationError, match=r"must contain \{source\}"):
        PromptConfig(source_format="{text}")


def test_chunk_text_that_looks_like_a_placeholder_is_not_substituted():
    prompt = build_grounded_prompt("REAL", ["see {question} and {context}"], [{"source": "a.md"}])
    assert "[Source: a.md]\nsee {question} and {context}" in prompt
    assert prompt.endswith("Question: REAL\nAnswer:")


def test_braces_in_the_template_that_are_not_placeholders_survive():
    prompt = PromptConfig(template='Reply as JSON like {"a": 1}.\n{context}\n{question}')
    result = build_grounded_prompt("q?", ["text"], [{"source": "a.md"}], prompt)
    assert result == 'Reply as JSON like {"a": 1}.\n[Source: a.md]\ntext\nq?'


def test_format_context_joins_the_formatted_passages():
    passages = [("a.md", "one"), ("b.md", "two")]

    assert format_context(passages, PromptConfig()) == "[Source: a.md]\none\n\n[Source: b.md]\ntwo"
