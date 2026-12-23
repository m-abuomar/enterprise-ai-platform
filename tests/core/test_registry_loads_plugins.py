"""Each registry imports its own plugins on the first lookup (2.6.7).

Every case runs in a fresh interpreter that imports only the module holding the registry.
"""

import subprocess
import sys
import types

import pytest

from eai.registry import Registry

REGISTRIES = [
    ("eai.chunking.base", "CHUNKING_STRATEGIES"),
    ("eai.embeddings.base", "EMBEDDING_PROVIDERS"),
    ("eai.vector_db.base", "VECTOR_DB_ADAPTERS"),
    ("eai.llm.base", "LLM_PROVIDERS"),
    ("eai.loaders.base", "DOCUMENT_LOADERS"),
    ("eai.mcp.client.transport.base", "MCP_CONNECTIONS"),
]


@pytest.mark.parametrize(
    ("module", "attribute"), REGISTRIES, ids=[attribute for _, attribute in REGISTRIES]
)
def test_a_lookup_finds_the_plugins_without_any_other_import(module, attribute):
    code = f"from {module} import {attribute}\nprint(len({attribute}.names()))\n"

    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stderr
    assert int(result.stdout.strip().splitlines()[-1]) > 0


@pytest.fixture
def make_package(tmp_path, monkeypatch):
    """A throwaway plugin package: returns a function that writes it and builds its registry."""
    monkeypatch.syspath_prepend(str(tmp_path))
    name = f"plugins_{tmp_path.name}"
    holder = types.ModuleType(f"holder_{tmp_path.name}")
    monkeypatch.setitem(sys.modules, holder.__name__, holder)

    def make(**modules):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "__init__.py").write_text("")
        for module, plugin in modules.items():
            (folder / f"{module}.py").write_text(
                f"from {holder.__name__} import REGISTRY\n\n\n"
                f"@REGISTRY.register('{plugin}')\nclass Plugin:\n    pass\n"
            )
        holder.REGISTRY = Registry("widget", set_name=False, plugins=name)
        return holder.REGISTRY

    yield make

    for loaded in [m for m in sys.modules if m.split(".")[0] == name]:
        del sys.modules[loaded]


def test_a_new_file_is_found_and_an_underscore_file_is_skipped(make_package):
    registry = make_package(second="b", first="a", _helper="hidden")

    assert registry.names() == ["a", "b"]


def test_a_plugin_from_outside_clashes_when_it_is_added(make_package):
    registry = make_package(first="a")

    with pytest.raises(ValueError, match="Widget 'a' already registered"):
        registry.add("a", object())
