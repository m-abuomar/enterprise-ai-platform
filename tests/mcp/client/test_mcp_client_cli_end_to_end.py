"""End-to-end check of the MCP command line client against the real server (Story 2.4.3, part b).

Every test runs `python -m eai.mcp.client` as a subprocess, as a user would, against the real
server on the fixture collection. The model is a stub (tests/mcp/support/ollama_stub.py),
so the answer is fixed text and no real model is needed. Over stdio the client starts the
server itself; with
--url the tests start one real server for the whole module.
"""

import json
import os
import re
import subprocess
import sys
import time

import pytest

from tests.mcp.server.mcp_server_fixture import (
    COLLECTION,
    CORPUS,
    QUESTION,
    build_fixture_collection,
)
from tests.mcp.server.real_server_helpers import (
    TIMEOUT_SECONDS,
    real_http_server,
    real_server_processes,
)
from tests.mcp.support.mcp_test_helpers import free_port
from tests.mcp.support.ollama_stub import STUB_ANSWER, ollama_stub
from tests.support.paths import SRC

pytestmark = pytest.mark.live

CLOSED_PORT_HOST = "http://127.0.0.1:1"
UNKNOWN_URI = "eai://nope"
TEMPLATE_URIS = [
    "eai://sources/type/{doc_type}",
    "eai://sources/source/{source}",
    "eai://chunks/type/{doc_type}",
    "eai://chunks/source/{source}",
    "eai://chunks/source/{source}/{chunk_index}",
    "eai://chunks/chunk/{chunk_id}",
]
HIT_LINE = re.compile(r"^- \S+ chunk \d+ distance \d+\.\d{4}$", re.MULTILINE)


def client_env(ollama_host=None, collection=None):
    """This process's environment plus PYTHONPATH, and optionally OLLAMA_HOST and the collection."""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC)
    if ollama_host is not None:
        env["OLLAMA_HOST"] = ollama_host
    if collection is not None:
        env["EAI_MCP_COLLECTION"] = collection
    return env


def run_client(args, env):
    """Run the client command line; return the finished process (text output)."""
    return subprocess.run(
        [sys.executable, "-m", "eai.mcp.client", *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=TIMEOUT_SECONDS,
    )


def assert_no_leftover_server(before):
    """Wait a little for the child to go, then check no new server process is running."""
    deadline = time.monotonic() + 30
    while real_server_processes() != before and time.monotonic() < deadline:
        time.sleep(0.5)
    assert real_server_processes() == before


def chat_requests(requests):
    return [item for item in requests if item[0] == "/api/chat"]


@pytest.fixture(scope="module")
def fixture_collection():
    build_fixture_collection()


@pytest.fixture(scope="module")
def http_stub():
    with ollama_stub() as (url, requests):
        yield url, requests


@pytest.fixture(scope="module")
def http_url(tmp_path_factory, fixture_collection, http_stub):
    """One real server over streamable HTTP for the module, with the stub as its model."""
    stub_url, _requests = http_stub
    before = real_server_processes()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("OLLAMA_HOST", stub_url)
        directory = tmp_path_factory.mktemp("mcp_cli_e2e")
        with real_http_server(directory, collection=COLLECTION) as (_proc, port, _stderr):
            yield f"http://127.0.0.1:{port}/mcp"
    assert_no_leftover_server(before)


# --- over stdio: the client starts the server -------------------------------------------------


def test_ask_over_stdio_prints_the_stub_answer_and_two_sources(fixture_collection):
    before = real_server_processes()
    with ollama_stub() as (stub_url, requests):
        env = client_env(ollama_host=stub_url, collection=COLLECTION)
        done = run_client(
            ["--question", QUESTION, "--k", "2", "--doc-type", "primary"],
            env,
        )

    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert lines[0] == STUB_ANSWER
    assert lines[1] == ""
    assert lines[2] == "Sources:"
    source_lines = lines[3:]
    assert len(source_lines) == 2
    assert all(line.startswith("- ") for line in source_lines)
    assert "- dev-environment.md" in source_lines
    assert len(chat_requests(requests)) == 1
    assert_no_leftover_server(before)


def test_read_resource_over_stdio_returns_the_fixture_sources(fixture_collection):
    before = real_server_processes()
    env = client_env(ollama_host=CLOSED_PORT_HOST, collection=COLLECTION)
    done = run_client(["--read-resource", "eai://sources"], env)

    assert done.returncode == 0, done.stderr
    text = json.dumps(json.loads(done.stdout))
    for source, _doc_type, _body in CORPUS:
        assert source in text
    assert "chunk_count" in text
    assert_no_leftover_server(before)


# --- with --url: one real server for the module -----------------------------------------------


def test_ask_over_http_prints_the_stub_answer(http_url, http_stub):
    _stub_url, requests = http_stub
    done = run_client(
        ["--url", http_url, "--question", QUESTION, "--k", "2", "--doc-type", "primary"],
        client_env(),
    )

    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert lines[0] == STUB_ANSWER
    assert "Sources:" in lines
    assert len(chat_requests(requests)) >= 1


def test_ask_with_show_hits_prints_the_raw_hit_lines(http_url):
    done = run_client(
        [
            "--url",
            http_url,
            "--question",
            QUESTION,
            "--k",
            "2",
            "--doc-type",
            "primary",
            "--show-hits",
        ],
        client_env(),
    )

    assert done.returncode == 0, done.stderr
    assert "Search hits (raw vector order):" in done.stdout
    assert len(HIT_LINE.findall(done.stdout)) >= 1


def test_show_hits_with_a_doc_type_lists_only_that_type(http_url):
    primary = {source for source, doc_type, _body in CORPUS if doc_type == "primary"}
    meta = {source for source, doc_type, _body in CORPUS if doc_type == "meta"}
    hit_source = re.compile(r"^- (\S+) chunk \d+ distance \d+\.\d{4}$", re.MULTILINE)

    def hit_sources(*extra):
        args = ["--url", http_url, "--question", QUESTION, "--k", "6", *extra, "--show-hits"]
        done = run_client(args, client_env())
        assert done.returncode == 0, done.stderr
        return set(hit_source.findall(done.stdout))

    assert meta <= hit_sources()
    assert hit_sources("--doc-type", "primary") <= primary
    assert hit_sources("--doc-type", "meta") == meta


def test_list_resources_over_http_prints_resources_and_templates(http_url):
    done = run_client(["--url", http_url, "--list-resources"], client_env())

    assert done.returncode == 0, done.stderr
    assert "eai://sources" in done.stdout
    assert "eai://chunks" in done.stdout
    for template in TEMPLATE_URIS:
        assert template in done.stdout


def test_read_resource_over_http_returns_json_with_the_fixture_sources(http_url):
    done = run_client(["--url", http_url, "--read-resource", "eai://sources"], client_env())

    assert done.returncode == 0, done.stderr
    text = json.dumps(json.loads(done.stdout))
    for source, _doc_type, _body in CORPUS:
        assert source in text


def test_unknown_uri_exits_1_with_the_server_message(http_url):
    done = run_client(["--url", http_url, "--read-resource", UNKNOWN_URI], client_env())

    assert done.returncode == 1
    assert done.stderr == "Error: Unknown resource: eai://nope\n"


def test_doc_type_all_exits_1_with_an_error(http_url):
    done = run_client(
        ["--url", http_url, "--question", QUESTION, "--doc-type", "all"],
        client_env(),
    )

    assert done.returncode == 1
    assert done.stderr.startswith("Error: ")


def test_a_tiny_ask_timeout_exits_4(http_url):
    """Keep this last among the --url tests: it abandons an ask on the shared server."""
    done = run_client(
        ["--url", http_url, "--question", QUESTION, "--ask-timeout", "0.001"],
        client_env(),
    )

    assert done.returncode == 4


# --- no server needed -------------------------------------------------------------------------


def test_a_closed_port_exits_3():
    url = f"http://127.0.0.1:{free_port()}/mcp"
    done = run_client(["--url", url, "--question", QUESTION], client_env())

    assert done.returncode == 3


def test_no_arguments_exits_2_with_the_usage_line():
    done = run_client([], client_env())

    assert done.returncode == 2
    assert "usage:" in done.stderr.lower()


def test_list_resources_with_k_exits_2():
    done = run_client(["--list-resources", "--k", "3"], client_env())

    assert done.returncode == 2
