"""Unit tests for the MCP consumer core (Story 2.3.3): a fake session, no subprocess, no Ollama.

Tool names, argument names, timeouts and exit codes are literals on purpose, so a change in
the consumer fails loudly.
"""

import asyncio
import subprocess
import sys
from types import SimpleNamespace

import pytest
from mcp import MCPError

from eai.mcp.client.consumer import (
    ConsumerError,
    ConsumerTimeout,
    ToolFailed,
    UnexpectedResult,
    run_question,
)
from tests.support.paths import SRC

QUESTION = "Should I create a venv inside the Dev Container?"
HITS = [{"id": "a::1", "source": "dev-environment.md", "chunk_index": 0, "distance": 0.33}]


def tool_result(structured=None, text="", is_error=False):
    return SimpleNamespace(
        is_error=is_error,
        content=[SimpleNamespace(text=text)],
        structured_content=structured,
    )


SEARCH_OK = tool_result({"result": HITS})
ASK_OK = tool_result(
    {
        "answer": "No, it is redundant.",
        "sources": ["dev-environment.md", "dev-environment.md"],
        "contexts": ["first context", "second context"],
    }
)


class FakeSession:
    def __init__(self, replies, tools=("search", "ask")):
        self.replies = dict(replies)
        self.tools = tools
        self.calls = []

    async def list_tools(self):
        self.calls.append(("list_tools",))
        return SimpleNamespace(tools=[SimpleNamespace(name=n) for n in self.tools])

    async def call_tool(self, name, arguments, *, read_timeout_seconds=None):
        self.calls.append((name, arguments, read_timeout_seconds))
        reply = self.replies[name]
        if isinstance(reply, Exception):
            raise reply
        return reply


def good_session(**replies):
    return FakeSession({"search": SEARCH_OK, "ask": ASK_OK, **replies})


def run(session, **kwargs):
    return asyncio.run(run_question(session, QUESTION, **kwargs))


def test_the_default_call_sequence_is_list_tools_then_ask():
    session = good_session()
    run(session)
    assert [call[0] for call in session.calls] == ["list_tools", "ask"]


def test_with_hits_the_sequence_is_list_tools_then_search_then_ask():
    session = good_session()
    run(session, with_hits=True)
    assert [call[0] for call in session.calls] == ["list_tools", "search", "ask"]


def test_search_is_not_called_unless_hits_are_asked_for():
    broken_search = tool_result(text="Error executing tool search: boom", is_error=True)
    session = good_session(search=broken_search)
    result = run(session)
    assert result.answer == "No, it is redundant."
    assert "search" not in [call[0] for call in session.calls]


def test_k_and_doc_type_reach_ask():
    session = good_session()
    run(session, k=3, doc_type="primary")
    assert session.calls[1][1] == {"question": QUESTION, "k": 3, "doc_type": "primary"}


def test_k_and_doc_type_reach_both_tools_with_hits():
    session = good_session()
    run(session, k=3, doc_type="primary", with_hits=True)
    assert session.calls[1][1] == {
        "query": QUESTION,
        "rerank": False,
        "k": 3,
        "doc_type": "primary",
    }
    assert session.calls[2][1] == {"question": QUESTION, "k": 3, "doc_type": "primary"}


def test_k_and_doc_type_are_left_out_when_not_given():
    session = good_session()
    run(session, with_hits=True)
    assert session.calls[1][1] == {"query": QUESTION, "rerank": False}
    assert session.calls[2][1] == {"question": QUESTION}


def test_default_timeouts_are_60_seconds_for_search_and_300_for_ask():
    session = good_session()
    run(session, with_hits=True)
    assert session.calls[1][2] == 60.0
    assert session.calls[2][2] == 300.0


def test_the_default_ask_timeout_applies_without_hits():
    session = good_session()
    run(session)
    assert session.calls[1][2] == 300.0


def test_custom_timeouts_reach_the_calls():
    session = good_session()
    run(session, with_hits=True, search_timeout=7.0, ask_timeout=9.0)
    assert session.calls[1][2] == 7.0
    assert session.calls[2][2] == 9.0


def test_the_result_carries_the_answer_sources_and_contexts_and_no_hits_by_default():
    result = run(good_session())
    assert result.answer == "No, it is redundant."
    assert result.sources == ["dev-environment.md", "dev-environment.md"]
    assert result.contexts == ["first context", "second context"]
    assert result.hits == []


def test_with_hits_the_result_carries_the_search_hits():
    assert run(good_session(), with_hits=True).hits == HITS


def test_a_missing_ask_tool_fails_before_any_call_and_exits_4():
    session = FakeSession({}, tools=("search",))
    with pytest.raises(UnexpectedResult) as caught:
        run(session)
    assert caught.value.exit_code == 4
    assert str(caught.value) == "the server does not offer: ask"
    assert [call[0] for call in session.calls] == ["list_tools"]


def test_search_is_not_required_without_hits():
    session = FakeSession({"ask": ASK_OK}, tools=("ask",))
    assert run(session).answer == "No, it is redundant."


def test_hits_need_the_search_tool():
    session = FakeSession({"ask": ASK_OK}, tools=("ask",))
    with pytest.raises(UnexpectedResult) as caught:
        run(session, with_hits=True)
    assert caught.value.exit_code == 4
    assert str(caught.value) == "the server does not offer: search"
    assert [call[0] for call in session.calls] == ["list_tools"]


def test_a_search_error_result_exits_1_with_the_server_message_and_skips_ask():
    message = "Error executing tool search: unknown doc_type 'x'; use 'primary' or 'meta'"
    session = good_session(search=tool_result(text=message, is_error=True))
    with pytest.raises(ToolFailed) as caught:
        run(session, with_hits=True)
    assert caught.value.exit_code == 1
    assert str(caught.value) == message
    assert [call[0] for call in session.calls] == ["list_tools", "search"]


def test_an_ask_error_result_exits_1_with_the_server_message():
    message = "Error executing tool ask: ConnectionError: Failed to connect to Ollama"
    session = good_session(ask=tool_result(text=message, is_error=True))
    with pytest.raises(ToolFailed) as caught:
        run(session)
    assert caught.value.exit_code == 1
    assert str(caught.value) == message


def test_a_call_timeout_exits_4_and_names_the_tool_and_the_limit():
    timeout_error = MCPError(-32001, "Request 'tools/call' timed out")
    session = good_session(ask=timeout_error)
    with pytest.raises(ConsumerTimeout) as caught:
        run(session, ask_timeout=5.0)
    assert caught.value.exit_code == 4
    assert str(caught.value) == "ask did not answer within 5 s"


def test_another_protocol_error_exits_4_with_its_code():
    session = good_session(search=MCPError(-32603, "internal"))
    with pytest.raises(ConsumerError) as caught:
        run(session, with_hits=True)
    assert caught.value.exit_code == 4
    assert "-32603" in str(caught.value)


def test_a_result_without_structured_content_exits_4():
    session = good_session(ask=tool_result(structured=None, text="plain"))
    with pytest.raises(UnexpectedResult) as caught:
        run(session)
    assert caught.value.exit_code == 4
    assert str(caught.value) == "ask returned no structured content"


def test_an_ask_result_without_contexts_exits_4():
    session = good_session(ask=tool_result({"answer": "x", "sources": []}))
    with pytest.raises(UnexpectedResult) as caught:
        run(session)
    assert caught.value.exit_code == 4
    assert str(caught.value) == "ask returned no answer, sources or contexts"


def test_importing_the_consumer_loads_no_heavy_modules():
    code = (
        "import sys; import eai.mcp.client.consumer; "
        "print(sorted(m for m in ('chromadb', 'sentence_transformers', 'torch') "
        "if m in sys.modules))"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        env={"PATH": "/usr/bin:/usr/local/bin", "PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    assert done.stdout.strip() == "[]"


def test_the_printed_hits_are_asked_for_without_reranking():
    session = good_session()

    run(session, with_hits=True)

    search = next(call for call in session.calls if call[0] == "search")
    assert search[1]["rerank"] is False
