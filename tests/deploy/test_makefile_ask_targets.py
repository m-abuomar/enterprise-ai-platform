"""The make targets that ask a question on the VM, and the local smoke target."""

import importlib.util
import re

import pytest

from tests.deploy.test_makefile_mcp_targets import lines, rule

VM_ASKS = {
    "deploy-rag-query": "eai.scripts.rag.rag_query",
    "deploy-agent-ask": "eai.scripts.agents.agent_ask",
    "deploy-multi-agent-ask": "eai.scripts.agents.multi_agent_ask",
    "deploy-multi-agent-mcp-ask": "eai.scripts.agents.multi_agent_ask",
    "deploy-mcp-ask": "eai.mcp.client",
}
TARGETS = [*VM_ASKS, "multi-agent-mcp-ask", "smoke"]


@pytest.mark.parametrize(("target", "module"), VM_ASKS.items())
def test_the_target_asks_on_the_vm_with_the_right_module(target, module):
    _, recipe = rule(target)

    assert f'python -m {module} --question "$(QUESTION)"' in recipe
    assert "$(VM_SSH)" in recipe
    assert f"make {target} QUESTION=" in recipe
    assert importlib.util.find_spec(module)


def test_mcp_ask_uses_the_running_server():
    _, recipe = rule("deploy-mcp-ask")

    assert re.search(r"\bexec -T mcp\b", recipe)
    assert "--url http://127.0.0.1:3001/mcp" in recipe


@pytest.mark.parametrize("target", ["multi-agent-mcp-ask", "deploy-multi-agent-mcp-ask"])
def test_the_mcp_asks_choose_mcp_retrieval(target):
    _, recipe = rule(target)

    assert "--retrieval mcp" in recipe


def test_the_vm_mcp_ask_runs_in_the_client_service():
    _, recipe = rule("deploy-multi-agent-mcp-ask")

    assert re.search(r"run --rm -T mcp-client\b", recipe)


def test_the_old_name_is_gone():
    assert not any(line.startswith("deploy-query:") for line in lines())


def test_smoke_runs_the_same_checks_as_the_vm():
    _, recipe = rule("smoke")

    assert "python -m eai.scripts.smoke_checks" in recipe


@pytest.mark.parametrize("target", TARGETS)
def test_the_target_is_phony_and_in_help(target):
    phony = [name for line in lines() if line.startswith(".PHONY:") for name in line.split()[1:]]
    _, help_recipe = rule("help")

    assert target in phony
    assert re.search(rf"(?<![\w-]){re.escape(target)}(?![\w-])", help_recipe)
