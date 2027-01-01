"""One small registry shared by the plugin families (2.5.4).

Chunking strategies, embedding providers, vector DB adapters, LLM providers, MCP client
connections, agent clients and document loaders each keep their own Registry instance and
register with the same decorator: `@SOME_REGISTRY.register("name")`. Document loaders register
through
`add(extension, instance)` instead, because one loader serves several extensions.

A name can be registered only once: a second registration raises ValueError.
`plugins` names the package that holds the registry's plugin modules. On the first lookup every
module in it is imported, except names that start with "_", so a new plugin is just a new file.
A plugin that lives elsewhere registers when its owner imports it; adding it loads the built-in
plugins first, so a name clash is reported at that import.

set_name=True also sets `cls.name` to the registered name (chunking, embeddings, vector DB).

`kind` is the lower-case label used in the messages, for example "vector DB adapter":
"Unknown vector DB adapter 'x'. Available: [...]" and "Vector DB adapter 'x' already registered".
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class Registry(Generic[T]):
    def __init__(
        self,
        kind: str,
        *,
        set_name: bool,
        plugins: str | None = None,
    ) -> None:
        self.kind = kind
        self._set_name = set_name
        self._items: dict[str, T] = {}
        self._plugins = plugins
        self._loaded = plugins is None

    def _load(self) -> None:
        """Import every module of the plugins package, once. A failed import is retried."""
        if self._loaded:
            return
        package = importlib.import_module(self._plugins)
        for module in pkgutil.iter_modules(package.__path__):
            if not module.name.startswith("_"):
                importlib.import_module(f"{self._plugins}.{module.name}")
        self._loaded = True

    def register(self, name: str) -> Callable[[T], T]:
        """Decorator: register the decorated class under `name` and return it unchanged."""

        def decorator(item: T) -> T:
            self.add(name, item)
            if self._set_name:
                item.name = name  # type: ignore[attr-defined]
            return item

        return decorator

    def add(self, key: str, item: T) -> None:
        """Store `item` under `key`, or raise ValueError if it is taken."""
        owner = getattr(item, "__module__", "")
        if not self._loaded and not owner.startswith(f"{self._plugins}."):
            self._load()  # a plugin from outside: built-ins first
        if key in self._items:
            label = self.kind[:1].upper() + self.kind[1:]
            raise ValueError(f"{label} '{key}' already registered")
        self._items[key] = item

    def get(self, key: str) -> T | None:
        self._load()
        return self._items.get(key)

    def require(self, name: str) -> T:
        """The item registered under `name`, or raise ValueError listing the names."""
        self._load()
        try:
            return self._items[name]
        except KeyError:
            raise ValueError(
                f"Unknown {self.kind} '{name}'. Available: {list(self._items)}"
            ) from None

    def create(self, name: str, *args: Any, **kwargs: Any) -> Any:
        """Instantiate the class registered under `name`, or raise ValueError listing the names."""
        return self.require(name)(*args, **kwargs)

    def names(self) -> list[str]:
        self._load()
        return list(self._items)

    def values(self) -> list[T]:
        self._load()
        return list(self._items.values())

    def items(self) -> list[tuple[str, T]]:
        self._load()
        return list(self._items.items())

    def __len__(self) -> int:
        self._load()
        return len(self._items)

    def __contains__(self, key: object) -> bool:
        self._load()
        return key in self._items
