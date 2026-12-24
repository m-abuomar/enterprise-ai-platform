"""eai.mcp.server.app: registration, results through the SDK client, main() (2.2.3).

In-memory client and fakes only: no Chroma, no models, no subprocess server.
"""

import asyncio
import os
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest
from mcp import Client

from eai.mcp.server import app as app_module
from eai.mcp.server.context import collection_override
from eai.settings import AppConfig
from tests.support.paths import SRC

RESULT = {
    "ids": [["a.md::1", "b.md::2"]],
    "documents": [["first text", "second text"]],
    "metadatas": [
        [
            {"source": "a.md", "chunk_index": 0, "doc_type": "primary"},
            {"source": "b.md", "chunk_index": 4, "doc_type": "meta"},
        ]
    ],
    "distances": [[0.25, 0.75]],
}


class FakeAdapter:
    def __init__(self, count=5):
        self._count = count
        self.queries = []

    def count(self):
        return self._count

    def query(self, query_text, k=3, doc_type=None):
        self.queries.append((query_text, k, doc_type))
        return RESULT


def make_context(adapter):
    return SimpleNamespace(adapter=adapter, config=AppConfig(), llm=None)


async def _describe(server):
    async with Client(server) as client:
        listed = await client.list_tools()
        return client.server_info, [tool.name for tool in listed.tools]


async def _call(server, name, arguments):
    async with Client(server) as client:
        return await client.call_tool(name, arguments)


def test_the_server_reports_its_name_and_version_and_offers_search_and_ask():
    server = app_module.create_server(make_context(FakeAdapter()))

    info, names = asyncio.run(_describe(server))

    assert (info.name, info.version) == ("eai", "1.0.0")
    assert sorted(names) == ["ask", "search"]


def test_search_returns_hits_through_the_client_and_forwards_the_arguments():
    adapter = FakeAdapter()
    server = app_module.create_server(make_context(adapter))

    result = asyncio.run(_call(server, "search", {"query": "my question", "k": 2}))

    assert result.is_error is False
    hits = result.structured_content["result"]
    assert [hit["id"] for hit in hits] == ["a.md::1", "b.md::2"]
    assert hits[0]["distance"] == 0.25
    assert adapter.queries == [("my question", 2, None)]


def test_an_empty_collection_comes_back_as_a_readable_error_result():
    server = app_module.create_server(make_context(FakeAdapter(count=0)))

    result = asyncio.run(_call(server, "search", {"query": "q"}))

    assert result.is_error is True
    assert "the collection is empty" in result.content[0].text


def test_a_blank_query_comes_back_as_a_readable_error_result():
    server = app_module.create_server(make_context(FakeAdapter()))

    result = asyncio.run(_call(server, "search", {"query": "   "}))

    assert result.is_error is True
    assert "query must not be empty" in result.content[0].text


def test_the_default_port_is_3001():
    assert app_module.build_parser().parse_args([]).port == 3001


def test_the_default_host_is_loopback():
    assert app_module.build_parser().parse_args([]).host == "127.0.0.1"


def test_an_unknown_transport_is_rejected():
    with pytest.raises(SystemExit):
        app_module.build_parser().parse_args(["--transport", "sse"])


class RecordingServer:
    def __init__(self):
        self.runs = []

    def run(self, *args, **kwargs):
        self.runs.append((args, kwargs))


@pytest.fixture
def recording(monkeypatch):
    fake = RecordingServer()
    monkeypatch.setattr(app_module, "build_context", lambda: make_context(FakeAdapter()))
    monkeypatch.setattr(app_module, "create_server", lambda context, **kwargs: fake)
    return fake


def assert_http_run_with_host_check(runs, expected):
    """One streamable-http run with exactly `expected` plus the Host and Origin check (2.6.3)."""
    assert len(runs) == 1
    args, kwargs = runs[0]
    security = kwargs.pop("transport_security")
    assert args == ()
    assert kwargs == expected
    assert security.enable_dns_rebinding_protection is True
    assert security.allowed_hosts == ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    assert security.allowed_origins == [
        "http://127.0.0.1:*",
        "http://localhost:*",
        "http://[::1]:*",
    ]


def test_main_runs_stdio_by_default(recording):
    assert app_module.main([]) == 0
    assert recording.runs == [((), {})]


def test_main_runs_streamable_http_on_the_given_port(recording):
    code = app_module.main(["--transport", "streamable-http", "--port", "3055"])

    assert code == 0
    expected = {"transport": "streamable-http", "host": "127.0.0.1", "port": 3055}
    assert_http_run_with_host_check(recording.runs, expected)


def test_main_passes_the_host_to_streamable_http(recording):
    code = app_module.main(
        ["--transport", "streamable-http", "--host", "0.0.0.0", "--port", "3055"]
    )

    expected = {"transport": "streamable-http", "host": "0.0.0.0", "port": 3055}
    assert code == 0
    assert_http_run_with_host_check(recording.runs, expected)


def test_main_ignores_the_host_for_stdio(recording):
    assert app_module.main(["--host", "0.0.0.0"]) == 0
    assert recording.runs == [((), {})]


def test_main_keeps_the_server_running_and_logs_the_reason_when_setup_fails(monkeypatch, caplog):
    def broken():
        raise RuntimeError("collection missing")

    fake = RecordingServer()
    contexts = []

    def create(context, ask_time_limit, **kwargs):
        contexts.append(context)
        return fake

    monkeypatch.setattr(app_module, "build_context", broken)
    monkeypatch.setattr(app_module, "create_server", create)

    assert app_module.main([]) == 0
    contexts[0]._thread.join(5)

    assert fake.runs == [((), {})]
    assert "cannot start: RuntimeError: collection missing" in caplog.text
    with pytest.raises(RuntimeError, match="collection missing"):
        getattr(contexts[0], "adapter")


def test_main_creates_the_server_and_runs_it_before_the_setup_has_finished(monkeypatch):
    release = threading.Event()
    fake = RecordingServer()
    seen = []

    def slow_build():
        release.wait(5)
        return make_context(FakeAdapter())

    def create(context, ask_time_limit, **kwargs):
        seen.append(context._done.is_set())
        return fake

    monkeypatch.setattr(app_module, "build_context", slow_build)
    monkeypatch.setattr(app_module, "create_server", create)
    try:
        assert app_module.main([]) == 0
        assert seen == [False]
        assert fake.runs == [((), {})]
    finally:
        release.set()


@pytest.mark.parametrize(
    "argv, expected",
    [([], 600.0), (["--setup-wait", "0"], 0.0), (["--setup-wait", "2.5"], 2.5)],
)
def test_main_passes_setup_wait_to_the_pending_context(monkeypatch, recording, argv, expected):
    waits = []

    def fake_pending(builder, wait_seconds, on_ready=None):
        waits.append(wait_seconds)
        return make_context(FakeAdapter())

    monkeypatch.setattr(app_module, "PendingContext", fake_pending)

    assert app_module.main(argv) == 0
    assert waits == [expected]


def test_offline_is_off_by_default_and_on_with_the_flag():
    parser = app_module.build_parser()
    assert parser.parse_args([]).offline is False
    assert parser.parse_args(["--offline"]).offline is True


def test_main_without_offline_leaves_hf_hub_offline_alone(monkeypatch, recording):
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    assert app_module.main([]) == 0
    assert os.environ["HF_HUB_OFFLINE"] == "0"
    monkeypatch.delenv("HF_HUB_OFFLINE")
    assert app_module.main([]) == 0
    assert "HF_HUB_OFFLINE" not in os.environ


def test_main_with_offline_sets_the_variable_before_the_pending_context(monkeypatch, recording):
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    seen = []

    def fake_pending(builder, wait_seconds, on_ready=None):
        seen.append(os.environ.get("HF_HUB_OFFLINE"))
        return make_context(FakeAdapter())

    monkeypatch.setattr(app_module, "PendingContext", fake_pending)

    assert app_module.main(["--offline"]) == 0
    assert seen == ["1"]


def test_the_set_up_thread_sees_offline_mode_when_the_flag_is_given(monkeypatch, recording):
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    ran = threading.Event()
    seen = []

    def build():
        seen.append(os.environ.get("HF_HUB_OFFLINE"))
        ran.set()
        return make_context(FakeAdapter())

    monkeypatch.setattr(app_module, "build_context", build)

    assert app_module.main(["--offline"]) == 0
    assert ran.wait(5)
    assert seen == ["1"]


def test_setup_wait_defaults_to_600_seconds():
    assert app_module.build_parser().parse_args([]).setup_wait == 600.0


@pytest.mark.parametrize("value, expected", [("0", 0.0), ("2.5", 2.5), ("600", 600.0)])
def test_setup_wait_accepts_zero_and_positive_numbers(value, expected):
    args = app_module.build_parser().parse_args(["--setup-wait", value])

    assert args.setup_wait == expected


@pytest.mark.parametrize("value", ["-1", "-0.5", "nan", "inf", "abc", ""])
def test_setup_wait_rejects_negative_non_finite_and_non_numeric_values(value):
    with pytest.raises(SystemExit) as stopped:
        app_module.build_parser().parse_args(["--setup-wait", value])

    assert stopped.value.code == 2


def test_importing_the_server_and_context_modules_loads_no_heavy_modules():
    code = (
        "import sys\n"
        "import eai.mcp.server.app, eai.mcp.server.context\n"
        "heavy = [m for m in ('chromadb', 'sentence_transformers', 'torch') if m in sys.modules]\n"
        "print('HEAVY:' + ','.join(heavy))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(SRC), "PATH": ""},
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "HEAVY:"


def test_collection_override_is_none_when_unset_or_blank():
    assert collection_override({}) is None
    assert collection_override({"EAI_MCP_COLLECTION": "   "}) is None


def test_collection_override_returns_the_trimmed_name():
    assert collection_override({"EAI_MCP_COLLECTION": " my_collection "}) == "my_collection"


@pytest.mark.parametrize("argv, expected", [([], 240.0), (["--ask-time-limit", "1.5"], 1.5)])
def test_main_passes_the_ask_time_limit_to_create_server(monkeypatch, argv, expected):
    fake = RecordingServer()
    seen = []

    def create(context, ask_time_limit, **kwargs):
        seen.append(ask_time_limit)
        return fake

    monkeypatch.setattr(app_module, "build_context", lambda: make_context(FakeAdapter()))
    monkeypatch.setattr(app_module, "create_server", create)

    assert app_module.main(argv) == 0
    assert seen == [expected]
