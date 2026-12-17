import pytest

from eai.registry import Registry


class Plain:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs


def make(kind="widget", duplicates="error", set_name=False):
    return Registry(kind, duplicates=duplicates, set_name=set_name)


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


def test_overwrite_mode_replaces_a_duplicate_silently():
    registry = make(duplicates="overwrite")

    class First:
        pass

    class Second:
        pass

    registry.register("same")(First)
    registry.register("same")(Second)

    assert registry.get("same") is Second
    assert len(registry) == 1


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
    registry = make(duplicates="overwrite")
    instance = Plain()
    registry.add(".pdf", instance)

    assert registry.get(".pdf") is instance
    assert registry.get(".nope") is None


def test_add_follows_the_duplicate_policy_of_the_registry():
    strict = make(duplicates="error")
    loose = make(duplicates="overwrite")
    strict.add("k", 1)
    loose.add("k", 1)

    with pytest.raises(ValueError, match="Widget 'k' already registered"):
        strict.add("k", 2)
    loose.add("k", 2)

    assert strict.get("k") == 1
    assert loose.get("k") == 2


def test_names_values_items_len_and_membership_follow_registration_order():
    registry = make(duplicates="overwrite")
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
