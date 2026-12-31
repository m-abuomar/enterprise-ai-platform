"""The make targets that start, stop and report on the MCP server on the VM.

The Makefile is read as text: the app container has no `make`.
"""

import re

import pytest

from tests.support.paths import REPO_ROOT

MAKEFILE = REPO_ROOT / "Makefile"
TARGETS = ["deploy-mcp-up", "deploy-mcp-down"]


def lines():
    # join backslash continuations so that a wrapped .PHONY list is one line
    return MAKEFILE.read_text(encoding="utf-8").replace("\\\n", " ").splitlines()


def rule(target):
    """Return the prerequisites and the recipe of a target."""
    all_lines = lines()
    for number, line in enumerate(all_lines):
        if line.startswith(f"{target}:"):
            prerequisites = line.split(":", 1)[1].split("#")[0].split()
            recipe = []
            for following in all_lines[number + 1 :]:
                if following.startswith("\t"):
                    recipe.append(following.strip())
                elif following.strip() and not following.startswith("#"):
                    break
            return prerequisites, "\n".join(recipe)
    raise AssertionError(f"no {target} target in the Makefile")


def test_deploy_mcp_up_syncs_the_files_first():
    prerequisites, _ = rule("deploy-mcp-up")

    assert "deploy-sync" in prerequisites


def test_deploy_mcp_up_starts_only_the_mcp_service_and_waits():
    _, recipe = rule("deploy-mcp-up")

    # healthy means set-up has finished (--ready-file), so waiting is worth it
    assert re.search(r"\bup -d --wait mcp\b", recipe)


def test_deploy_mcp_down_stops_only_the_mcp_service():
    _, recipe = rule("deploy-mcp-down")

    assert re.search(r"\bstop mcp\b", recipe)


@pytest.mark.parametrize("target", TARGETS)
def test_the_target_is_phony(target):
    phony = [name for line in lines() if line.startswith(".PHONY:") for name in line.split()[1:]]

    assert target in phony


@pytest.mark.parametrize("target", TARGETS)
def test_the_target_is_listed_in_help(target):
    _, recipe = rule("help")

    assert re.search(rf"(?<![\w-]){re.escape(target)}(?![\w-])", recipe)


def test_deploy_status_reads_the_mcp_memory_and_carries_on_if_it_cannot():
    _, recipe = rule("deploy-status")

    assert re.search(r"\bexec -T mcp\b", recipe)
    for name in ["memory.current", "memory.peak", "memory.swap.current", "memory.events"]:
        assert name in recipe
    assert recipe.index("|| echo") < recipe.index("free -m")
    assert recipe.count("($(VM_COMPOSE)") == 2  # each cd stays in its own subshell
