# tests/test_prompts.py

from eai.llm.prompts import build_grounded_prompt


def test_build_grounded_prompt_includes_source_citations():
    prompt = build_grounded_prompt("q?", ["chunk text"], [{"source": "file.md"}])
    assert "[Source: file.md]" in prompt
    assert "chunk text" in prompt
