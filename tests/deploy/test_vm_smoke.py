"""The MCP server checks of scripts/vm-smoke.sh, run with a fake docker."""

import os
import subprocess

import pytest

from tests.support.paths import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "vm-smoke.sh"

FAKE_DOCKER = """#!/usr/bin/env bash
case "$*" in
  "inspect eai-prod-mcp-1") exit "${MCP_MISSING:-0}" ;;
  *"inspect -f"*chroma*) echo healthy ;;
  *"inspect -f"*mcp*) echo "$MCP_STATE" ;;
  "image inspect"*) ;;
  compose*" exec "*) echo "$*" >> "$CALLS"; echo "Error: no route"; exit "${LIST_EXIT:-0}" ;;
  compose*" run "*) ;;
  *) exit 1 ;;
esac
"""
FAKE_FREE = """#!/usr/bin/env bash
echo "       total used free shared cache available"
echo "Mem:     952  418   90      4   478       533"
"""


@pytest.fixture
def smoke(tmp_path):
    tools = tmp_path / "bin"
    tools.mkdir()
    for name, text in [("docker", FAKE_DOCKER), ("free", FAKE_FREE)]:
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "CLOUDFLARE_ACCOUNT_ID=a\nCLOUDFLARE_API_TOKEN=t\n"
        "EAI_LLM_PROVIDER=cloudflare\nEAI_LLM_MODEL_NAME=m\n"
    )
    env_file.chmod(0o600)
    calls = tmp_path / "calls"

    def run(**settings):
        env = {
            **os.environ,
            "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
            "DEPLOY_DIR": str(tmp_path),
            "CALLS": str(calls),
            **settings,
        }
        done = subprocess.run(
            ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60
        )
        return done, calls.read_text() if calls.exists() else ""

    return run


def test_a_healthy_server_is_asked_for_its_resources(smoke):
    done, calls = smoke(MCP_STATE="running healthy")

    assert done.returncode == 0, done.stdout
    assert "ok   mcp container healthy" in done.stdout
    assert "ok   mcp lists its resources" in done.stdout
    assert "exec -T mcp python -m eai.mcp.client --list-resources" in calls


def test_a_server_that_cannot_list_fails_with_the_reason(smoke):
    done, _ = smoke(MCP_STATE="running healthy", LIST_EXIT="3")

    assert done.returncode == 1
    assert "FAIL mcp did not list its resources: Error: no route" in done.stdout


@pytest.mark.parametrize("state", ["running unhealthy", "running starting", "restarting unhealthy"])
def test_a_server_that_is_not_healthy_fails(smoke, state):
    done, calls = smoke(MCP_STATE=state)

    assert done.returncode == 1
    assert f"FAIL mcp container: {state}" in done.stdout
    assert calls == ""


def test_a_server_that_was_never_started_is_skipped(smoke):
    done, calls = smoke(MCP_MISSING="1")

    assert done.returncode == 0, done.stdout
    assert "skip mcp not started" in done.stdout
    assert calls == ""


def test_a_stopped_server_is_skipped(smoke):
    done, calls = smoke(MCP_STATE="exited unhealthy")

    assert done.returncode == 0, done.stdout
    assert "skip mcp stopped" in done.stdout
    assert calls == ""
