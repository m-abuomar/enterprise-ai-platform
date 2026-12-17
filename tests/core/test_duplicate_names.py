"""Every registry raises ValueError for a duplicate name (2.5.7).

The six registries are the real ones: importing the plugin packages fills them. Each case takes
a name that is already registered and adds it again. The add raises before it stores anything,
so the registry is unchanged. The expected messages are literals on purpose.
"""

import importlib

import pytest

import eai.mcp.client.transport.connections  # noqa: F401  (fills MCP_CONNECTIONS)
import eai.registrations  # noqa: F401  (fills the five plugin registries)

REGISTRIES = [
    ("eai.chunking.base", "CHUNKING_STRATEGIES", "Chunking strategy"),
    ("eai.embeddings.base", "EMBEDDING_PROVIDERS", "Embedding provider"),
    ("eai.vector_db.base", "VECTOR_DB_ADAPTERS", "Vector DB adapter"),
    ("eai.llm.base", "LLM_PROVIDERS", "LLM provider"),
    ("eai.loaders.base", "DOCUMENT_LOADERS", "Document loader"),
    ("eai.mcp.client.transport.base", "MCP_CONNECTIONS", "Connection"),
]


@pytest.mark.parametrize(
    ("module", "attribute", "label"),
    REGISTRIES,
    ids=[attribute for _, attribute, _ in REGISTRIES],
)
def test_a_duplicate_name_raises_value_error_and_keeps_the_first_entry(module, attribute, label):
    registry = getattr(importlib.import_module(module), attribute)
    assert len(registry) > 0, f"{attribute} is empty: its plugins were not imported"
    name = registry.names()[0]
    first = registry.get(name)

    with pytest.raises(ValueError) as info:
        registry.add(name, object())

    assert str(info.value) == f"{label} '{name}' already registered"
    assert registry.get(name) is first
