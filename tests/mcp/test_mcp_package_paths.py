"""The MCP packages live under eai.mcp (Story 2.3.5): pin the paths so a move is deliberate.

Also pins that `import mcp` still reaches the SDK when eai/mcp/ exists. The risk is a script
run from inside src/eai/, which puts that folder first on sys.path (measured in 2.3.5); the
repository starts everything from the repo root or src/, as these tests do.
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from tests.support.paths import REPO_ROOT, SRC

NEW_MODULES = [
    "eai.mcp",
    "eai.mcp.server",
    "eai.mcp.server.app",
    "eai.mcp.server.context",
    "eai.mcp.server.tools",
    "eai.mcp.server.resources",
    "eai.mcp.client",
    "eai.mcp.client.consumer",
    "eai.mcp.client.transport",
    "eai.mcp.client.transport.base",
    "eai.mcp.client.transport.connections",
    "eai.mcp.client.transport.connections.stdio",
    "eai.mcp.client.transport.connections.streamable_http",
]
OLD_MODULES = [
    "eai.mcp_server",
    "eai.mcp_client",
    "eai.mcp.server.server",
    "eai.mcp.client.stdio",
    "eai.mcp.client.streamable_http",
]


@pytest.mark.parametrize("name", NEW_MODULES)
def test_the_module_exists_at_its_new_path(name):
    assert importlib.util.find_spec(name) is not None


@pytest.mark.parametrize("name", OLD_MODULES)
def test_the_old_package_path_is_gone(name):
    assert importlib.util.find_spec(name) is None


def test_only_an_init_file_and_the_two_packages_sit_directly_under_eai_mcp():
    names = sorted(p.name for p in (SRC / "eai" / "mcp").iterdir() if p.name != "__pycache__")
    assert names == ["__init__.py", "client", "server"]


def test_import_mcp_still_reaches_the_sdk_from_the_repo_root():
    code = (
        "import eai.mcp, mcp\n"
        "print(eai.mcp.__file__)\n"
        "print(mcp.__file__)\n"
        "print(hasattr(mcp, 'Client'))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env={"PYTHONPATH": str(SRC), "PATH": ""},
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    ours, sdk, has_client = result.stdout.split("\n")[:3]
    assert Path(ours) == SRC / "eai" / "mcp" / "__init__.py"
    assert SRC / "eai" not in Path(sdk).parents
    assert has_client == "True"


def test_the_server_module_runs_and_prints_its_help():
    result = subprocess.run(
        [sys.executable, "-m", "eai.mcp.server", "--help"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env={"PYTHONPATH": str(SRC), "PATH": ""},
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "--transport" in result.stdout
