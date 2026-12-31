"""The grounded prompt: the question and the retrieved passages, formatted by config.llm.prompt."""

from __future__ import annotations

import re

from eai.settings import PromptConfig

_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _render(template: str, values: dict[str, str]) -> str:
    """Fill {name} placeholders in one pass over the template. Inserted text is never scanned
    again, so a chunk containing "{question}" stays as written, and braces that are not
    placeholders (JSON in the instructions, say) are left alone."""
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), template)


def format_context(passages: list[tuple[str, str]], prompt: PromptConfig) -> str:
    """Formats (source, text) pairs with config.llm.prompt and joins them."""
    return prompt.context_separator.join(
        _render(prompt.source_format, {"source": source, "text": text}) for source, text in passages
    )


def build_grounded_prompt(
    question: str,
    documents: list[str],
    metadatas: list[dict],
    prompt: PromptConfig | None = None,
) -> str:
    if prompt is None:
        prompt = PromptConfig()
    context = format_context(
        [(meta["source"], doc) for doc, meta in zip(documents, metadatas)], prompt
    )
    return _render(prompt.template, {"context": context, "question": question})
