"""Tests for scripts/mcp-inspect.sh using fake node, npx and mcp commands (Story 2.1.5).

The script runs with a PATH that holds a temporary folder of fake commands plus /usr/bin
and /bin, and with HOME pointing nowhere, so nvm is not loaded. The real Inspector is
never started.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mcp-inspect.sh"
BASH = shutil.which("bash")
SYSTEM_PATH = "/usr/bin:/bin"

pytestmark = pytest.mark.skipif(BASH is None, reason="bash not found")


def write_command(path, body):
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def on_system_path(command):
    return shutil.which(command, path=SYSTEM_PATH) is not None


def run_inspect(tmp_path, node_version=None, npx=False, mcp=False):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if node_version:
        write_command(bin_dir / "node", f'echo "{node_version}"')
    if npx:
        write_command(bin_dir / "npx", "exit 0")
    if mcp:
        write_command(bin_dir / "mcp", 'echo "fake mcp $*"')
    env = {"PATH": f"{bin_dir}:{SYSTEM_PATH}", "HOME": "/nonexistent"}
    command = [BASH, str(SCRIPT)]
    return subprocess.run(command, capture_output=True, text=True, env=env, timeout=30)


def test_missing_node_is_reported(tmp_path):
    if on_system_path("node"):
        pytest.skip("node is installed in /usr/bin or /bin")

    result = run_inspect(tmp_path)

    assert result.returncode == 2
    assert "node/npx not found" in result.stderr


def test_missing_npx_is_reported(tmp_path):
    if on_system_path("npx"):
        pytest.skip("npx is installed in /usr/bin or /bin")

    result = run_inspect(tmp_path, node_version="v24.22.2")

    assert result.returncode == 2
    assert "node/npx not found" in result.stderr


@pytest.mark.parametrize("version", ["v22.18.0", "v20.19.0"])
def test_old_node_is_rejected(tmp_path, version):
    result = run_inspect(tmp_path, node_version=version, npx=True, mcp=True)

    assert result.returncode == 2
    assert f"Node {version} is too old" in result.stderr
    assert "fake mcp" not in result.stdout


def test_node_22_19_is_accepted_and_starts_mcp_dev(tmp_path):
    result = run_inspect(tmp_path, node_version="v22.19.0", npx=True, mcp=True)

    assert result.returncode == 0
    assert "starting the Inspector" in result.stderr
    assert "fake mcp dev labs/mcp_hello_server.py" in result.stdout


def test_missing_mcp_is_reported(tmp_path):
    if on_system_path("mcp"):
        pytest.skip("mcp is installed in /usr/bin or /bin")

    result = run_inspect(tmp_path, node_version="v24.22.2", npx=True)

    assert result.returncode == 2
    assert "mcp command is not on PATH" in result.stderr
