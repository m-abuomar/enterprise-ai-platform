"""Import smoke tests: pin drift and broken scripts should fail loudly, not at 2am.

Background (1.6.2): requirements.txt pinned langchain-community 0.4.2, which silently broke
`import ragas`; nothing in the suite imported it, so nothing noticed.
"""

import ast
import importlib
import json
import pkgutil
import subprocess
import sys
from pathlib import Path

import eai.scripts

SRC = Path(__file__).resolve().parents[1] / "src"
# Third-party modules that src/ imports only optionally. Add a name here deliberately,
# with a reason, never to silence an unexplained failure.
OPTIONAL_THIRD_PARTY: set[str] = set()


def third_party_imports(source: str) -> set[str]:
    """Top-level names of non-stdlib, non-local absolute imports, skipping TYPE_CHECKING."""
    names: set[str] = set()

    def visit(node: ast.AST) -> None:
        if isinstance(node, ast.If) and "TYPE_CHECKING" in ast.unparse(node.test):
            for child in node.orelse:
                visit(child)
            return
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(ast.parse(source))
    return {name for name in names if name not in sys.stdlib_module_names and name != "eai"}


def test_scanner_finds_third_party_imports_only(tmp_path):
    source = (
        "from __future__ import annotations\n"
        "import os, yaml\n"
        "import numpy.linalg\n"
        "from pydantic import BaseModel\n"
        "from . import sibling\n"
        "import eai.settings\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    import only_for_typing\n"
        "def lazy():\n"
        "    import chromadb\n"
    )

    assert third_party_imports(source) == {"yaml", "numpy", "pydantic", "chromadb"}


def test_every_script_module_imports():
    failures = {}
    for module in pkgutil.iter_modules(eai.scripts.__path__, "eai.scripts."):
        try:
            importlib.import_module(module.name)
        except Exception as exc:
            failures[module.name] = f"{type(exc).__name__}: {exc}"

    assert not failures, failures


def test_every_third_party_package_src_imports_is_importable():
    needed: dict[str, set[str]] = {}
    for path in sorted(SRC.rglob("*.py")):
        for name in third_party_imports(path.read_text(encoding="utf-8")):
            needed.setdefault(name, set()).add(str(path.relative_to(SRC)))
    assert needed, "found no third-party imports: is SRC pointing at the right folder?"

    failures = {}
    for name in sorted(set(needed) - OPTIONAL_THIRD_PARTY):
        try:
            importlib.import_module(name)
        except Exception as exc:
            failures[name] = f"{type(exc).__name__}: {exc} (imported by {sorted(needed[name])})"

    assert not failures, failures


# Each swap point's registry: (module, attribute). Private names on purpose: the test pins
# that importing eai.registrations is enough to populate them.
SWAP_POINTS = {
    "chunking strategies": ("eai.chunking.base", "_STRATEGIES"),
    "embedding providers": ("eai.embeddings.base", "_PROVIDERS"),
    "document loaders": ("eai.loaders.base", "_LOADER_REGISTRY"),
    "LLM providers": ("eai.llm.base", "_REGISTRY"),
    "vector DB adapters": ("eai.vector_db.base", "_ADAPTERS"),
}


def test_registrations_populate_all_five_swap_points():
    """A fresh interpreter importing only eai.registrations must fill every registry."""
    code = (
        "import importlib, json\n"
        "import eai.registrations\n"
        f"points = {SWAP_POINTS!r}\n"
        "counts = {label: len(getattr(importlib.import_module(m), a))"
        " for label, (m, a) in points.items()}\n"
        "print(json.dumps(counts))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stderr
    counts = json.loads(result.stdout.strip().splitlines()[-1])
    assert set(counts) == set(SWAP_POINTS)
    empty = [label for label, size in counts.items() if size == 0]
    assert not empty, counts


def test_mcp_sdk_is_importable():
    """The MCP SDK is pinned in requirements.txt (2.1.3), but no module in src/ imports it yet,
    so the scan above cannot see it. Remove this test once src/ imports mcp (Story 2.2)."""
    mcp = importlib.import_module("mcp")
    server = importlib.import_module("mcp.server")

    assert hasattr(mcp, "Client")
    assert hasattr(server, "MCPServer")
