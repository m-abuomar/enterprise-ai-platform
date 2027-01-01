"""eai.registry.Registry: registering, lookup and loading plugins on the first lookup."""

import importlib
import subprocess
import sys
import types

import pytest

from eai.registry import Registry


class Plain:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs


def make(kind="widget", set_name=False):
    return Registry(kind, set_name=set_name)


def test_register_stores_the_class_and_returns_it_unchanged():
    registry = make()

    assert registry.register("plain")(Plain) is Plain
    assert registry.get("plain") is Plain


def test_register_works_as_a_decorator():
    registry = make()

    @registry.register("decorated")
    class Decorated:
        pass

    assert registry.get("decorated") is Decorated


def test_create_passes_positional_and_keyword_arguments_to_the_constructor():
    registry = make()
    registry.register("plain")(Plain)

    item = registry.create("plain", 1, key="v")

    assert type(item) is Plain
    assert item.args == (1,)
    assert item.kwargs == {"key": "v"}


def test_an_unknown_name_raises_and_lists_the_registered_names_in_order():
    registry = make(kind="vector DB adapter")
    registry.register("one")(Plain)
    registry.register("two")(Plain)

    with pytest.raises(ValueError) as info:
        registry.create("nope")

    assert str(info.value) == "Unknown vector DB adapter 'nope'. Available: ['one', 'two']"


def test_a_duplicate_name_raises_and_keeps_the_first_class():
    registry = make(kind="vector DB adapter")

    class First:
        pass

    class Second:
        pass

    registry.register("same")(First)

    with pytest.raises(ValueError) as info:
        registry.register("same")(Second)

    assert str(info.value) == "Vector DB adapter 'same' already registered"
    assert registry.get("same") is First


def test_set_name_sets_the_name_attribute_on_the_class():
    registry = make(set_name=True)

    class Named:
        pass

    registry.register("named")(Named)

    assert Named.name == "named"


def test_without_set_name_the_class_is_left_alone():
    registry = make(set_name=False)

    class Untouched:
        pass

    registry.register("x")(Untouched)

    assert not hasattr(Untouched, "name")


def test_a_rejected_duplicate_does_not_set_the_name_on_the_second_class():
    registry = make(set_name=True)

    class First:
        pass

    class Second:
        pass

    registry.register("same")(First)
    with pytest.raises(ValueError):
        registry.register("same")(Second)

    assert First.name == "same"
    assert not hasattr(Second, "name")


def test_add_and_get_work_for_any_object_and_get_returns_none_when_missing():
    registry = make()
    instance = Plain()
    registry.add(".pdf", instance)

    assert registry.get(".pdf") is instance
    assert registry.get(".nope") is None


def test_add_rejects_a_key_that_is_already_taken():
    registry = make()
    registry.add("k", 1)

    with pytest.raises(ValueError, match="Widget 'k' already registered"):
        registry.add("k", 2)

    assert registry.get("k") == 1


def test_names_values_items_len_and_membership_follow_registration_order():
    registry = make()
    registry.add("b", 2)
    registry.add("a", 1)

    assert registry.names() == ["b", "a"]
    assert registry.values() == [2, 1]
    assert registry.items() == [("b", 2), ("a", 1)]
    assert len(registry) == 2
    assert "a" in registry
    assert "z" not in registry


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("chunking strategy", "Chunking strategy 'x' already registered"),
        ("embedding provider", "Embedding provider 'x' already registered"),
        ("vector DB adapter", "Vector DB adapter 'x' already registered"),
        ("connection", "Connection 'x' already registered"),
    ],
)
def test_the_duplicate_message_capitalises_only_the_first_letter_of_the_kind(kind, expected):
    registry = make(kind=kind)
    registry.add("x", Plain)

    with pytest.raises(ValueError) as info:
        registry.add("x", Plain)

    assert str(info.value) == expected


def test_duplicates_raise_by_default():
    registry = Registry("widget", set_name=False)
    registry.add("k", Plain)

    with pytest.raises(ValueError, match="Widget 'k' already registered"):
        registry.add("k", Plain)


REGISTRIES = [
    ("eai.chunking.base", "CHUNKING_STRATEGIES", "Chunking strategy"),
    ("eai.embeddings.base", "EMBEDDING_PROVIDERS", "Embedding provider"),
    ("eai.vector_db.base", "VECTOR_DB_ADAPTERS", "Vector DB adapter"),
    ("eai.llm.base", "LLM_PROVIDERS", "LLM provider"),
    ("eai.agents.clients.base", "AGENT_CLIENTS", "Agent client"),
    ("eai.loaders.base", "DOCUMENT_LOADERS", "Document loader"),
    ("eai.mcp.client.transport.base", "MCP_CONNECTIONS", "Connection"),
]
REGISTRY_IDS = [attribute for _, attribute, _ in REGISTRIES]


@pytest.mark.parametrize(("module", "attribute", "label"), REGISTRIES, ids=REGISTRY_IDS)
def test_a_lookup_finds_the_plugins_without_any_other_import(module, attribute, label):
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


# Every real registry rejects a duplicate name (2.5.7). The messages are literals on purpose.


@pytest.mark.parametrize(
    ("module", "attribute", "label"),
    REGISTRIES,
    ids=REGISTRY_IDS,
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


def test_require_returns_the_item_and_raises_for_an_unknown_name():
    registry = Registry("thing", set_name=False)
    registry.add("one", 1)

    assert registry.require("one") == 1
    with pytest.raises(ValueError, match=r"Unknown thing 'two'. Available: \['one'\]"):
        registry.require("two")
