"""Tests for scripts/mcp-inspect.sh using fake node, npx and mcp commands (Story 2.1.5).

The script runs with a PATH that holds a temporary folder of fake commands plus /usr/bin
and /bin, and with HOME pointing nowhere, so nvm is not loaded. The real Inspector is
never started.
"""

import shutil
import subprocess

import pytest

from tests.support.paths import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "mcp-inspect.sh"
BASH = shutil.which("bash")
SYSTEM_PATH = "/usr/bin:/bin"

pytestmark = pytest.mark.skipif(BASH is None, reason="bash not found")


def write_command(path, body):
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def on_system_path(command):
    return shutil.which(command, path=SYSTEM_PATH) is not None


def run_inspect(tmp_path, node_version=None, npx=False, mcp=False, docker=None, args=()):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if node_version:
        write_command(bin_dir / "node", f'echo "{node_version}"')
    if npx:
        write_command(bin_dir / "npx", 'echo "fake npx $*"')
    if mcp:
        write_command(bin_dir / "mcp", 'echo "fake mcp $*"')
    if docker:
        exit_code = 0 if docker == "up" else 1
        write_command(
            bin_dir / "docker",
            f'[ "$*" = "compose exec -T app true" ] || exit 9\nexit {exit_code}',
        )
    env = {"PATH": f"{bin_dir}:{SYSTEM_PATH}", "HOME": "/nonexistent"}
    command = [BASH, str(SCRIPT), *args]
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
    assert "fake mcp dev labs/mcp/hello/mcp_hello_server.py" in result.stdout


def test_missing_mcp_is_reported(tmp_path):
    if on_system_path("mcp"):
        pytest.skip("mcp is installed in /usr/bin or /bin")

    result = run_inspect(tmp_path, node_version="v24.22.2", npx=True)

    assert result.returncode == 2
    assert "mcp command is not on PATH" in result.stderr


def test_unknown_server_is_rejected(tmp_path):
    result = run_inspect(tmp_path, node_version="v24.22.2", npx=True, mcp=True, args=["nope"])

    assert result.returncode == 2
    assert "unknown server 'nope'" in result.stderr
    assert "fake mcp" not in result.stdout


def test_hello_server_takes_no_options(tmp_path):
    result = run_inspect(
        tmp_path, node_version="v24.22.2", npx=True, mcp=True, args=["hello", "--cli"]
    )

    assert result.returncode == 2
    assert "takes no Inspector options" in result.stderr
    assert "fake mcp" not in result.stdout


def test_eai_starts_the_inspector_on_the_real_server(tmp_path):
    result = run_inspect(
        tmp_path,
        node_version="v24.22.2",
        npx=True,
        docker="up",
        args=["eai", "--cli", "--method", "tools/list"],
    )

    assert result.returncode == 0
    assert "starting the Inspector on eai.mcp.server" in result.stderr
    assert result.stdout.strip() == (
        "fake npx -y @modelcontextprotocol/inspector --cli --method tools/list "
        "docker compose exec -T app python -m eai.mcp.server"
    )


def test_eai_without_options_runs_only_the_server_command(tmp_path):
    result = run_inspect(tmp_path, node_version="v24.22.2", npx=True, docker="up", args=["eai"])

    assert result.returncode == 0
    assert result.stdout.strip() == (
        "fake npx -y @modelcontextprotocol/inspector "
        "docker compose exec -T app python -m eai.mcp.server"
    )


def test_eai_needs_a_running_app_container(tmp_path):
    result = run_inspect(tmp_path, node_version="v24.22.2", npx=True, docker="down", args=["eai"])

    assert result.returncode == 2
    assert "app container is not running" in result.stderr
    assert "fake npx" not in result.stdout


def test_eai_needs_docker(tmp_path):
    if on_system_path("docker"):
        pytest.skip("docker is installed in /usr/bin or /bin")

    result = run_inspect(tmp_path, node_version="v24.22.2", npx=True, args=["eai"])

    assert result.returncode == 2
    assert "app container is not running" in result.stderr
