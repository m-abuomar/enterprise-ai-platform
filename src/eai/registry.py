"""One small registry shared by the plugin families (2.5.4).

Chunking strategies, embedding providers, vector DB adapters, LLM providers, MCP client
connections and document loaders each keep their own Registry instance and register with the
same decorator: `@SOME_REGISTRY.register("name")`. Document loaders register through
`add(extension, instance)` instead, because one loader serves several extensions.

Two switches set what each registry does:

- duplicates: "error" raises ValueError for a name that is already registered, "overwrite"
  replaces it silently. All six registries use "error" (since 2.5.7); "overwrite" is
  still accepted and no registry uses it. "error" is the default.
- set_name: True also sets `cls.name` to the registered name (chunking, embeddings, vector DB).

`kind` is the lower-case label used in the messages, for example "vector DB adapter":
"Unknown vector DB adapter 'x'. Available: [...]" and "Vector DB adapter 'x' already registered".
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Generic, Literal, TypeVar

T = TypeVar("T")


class Registry(Generic[T]):
    def __init__(
        self,
        kind: str,
        *,
        duplicates: Literal["error", "overwrite"] = "error",
        set_name: bool,
    ) -> None:
        self.kind = kind
        self._duplicates = duplicates
        self._set_name = set_name
        self._items: dict[str, T] = {}

    def register(self, name: str) -> Callable[[T], T]:
        """Decorator: register the decorated class under `name` and return it unchanged."""

        def decorator(item: T) -> T:
            self.add(name, item)
            if self._set_name:
                item.name = name  # type: ignore[attr-defined]
            return item

        return decorator

    def add(self, key: str, item: T) -> None:
        """Store `item` under `key`, following the duplicate policy of this registry."""
        if self._duplicates == "error" and key in self._items:
            label = self.kind[:1].upper() + self.kind[1:]
            raise ValueError(f"{label} '{key}' already registered")
        self._items[key] = item

    def get(self, key: str) -> T | None:
        return self._items.get(key)

    def create(self, name: str, *args: Any, **kwargs: Any) -> Any:
        """Instantiate the class registered under `name`, or raise ValueError listing the names."""
        try:
            cls = self._items[name]
        except KeyError:
            raise ValueError(
                f"Unknown {self.kind} '{name}'. Available: {list(self._items)}"
            ) from None
        return cls(*args, **kwargs)

    def names(self) -> list[str]:
        return list(self._items)

    def values(self) -> list[T]:
        return list(self._items.values())

    def items(self) -> list[tuple[str, T]]:
        return list(self._items.items())

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, key: object) -> bool:
        return key in self._items
