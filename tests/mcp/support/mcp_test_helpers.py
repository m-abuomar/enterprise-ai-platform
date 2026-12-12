"""Shared helpers for the MCP hello-server tests (Story 2.1.5, merged in 2.1.6).

The /proc scan exists because the app image has no pgrep or ps (Linux only). The HTTP helpers
start the hello server on a free port.
"""

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.paths import REPO_ROOT

TIMEOUT_SECONDS = 300  # a guess: one real server start is 30 to 50 s


def find_processes(marker):
    """Return (pid, command line) for every running process whose command line contains
    marker, except this process."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        command = raw.replace(b"\0", b" ").decode(errors="replace")
        if marker in command:
            found.append((entry.name, command))
    return found


def hello_server_processes():
    """Return (pid, command line) for every running hello server, except this process."""
    return find_processes("labs.mcp_hello_server")


def free_port():
    """Ask the OS for a free port. Another process could take it before the server does."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def port_is_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def decode_json_or_event_stream(raw):
    """Decode a streamable-HTTP reply that is plain JSON or an event stream (Story 2.4.4).

    A call that arrives while the server set-up is still running was observed to come back as
    an event stream (a ": ping" comment, then "event: message" and "data: <json>"), a later
    call as plain JSON. Returns the JSON-RPC message; with several data lines, the last one.
    """
    text = raw.decode() if isinstance(raw, bytes) else raw
    stripped = text.lstrip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    data = [
        line.removeprefix("data:").strip() for line in text.splitlines() if line.startswith("data:")
    ]
    if not data:
        raise ValueError(f"neither JSON nor an event stream: {text[:200]!r}")
    return json.loads(data[-1])


def wait_for_port(port, proc, stderr_path, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            pytest.fail(f"server exited early with {proc.returncode}: {stderr_path.read_text()}")
        if port_is_open(port):
            return
        time.sleep(0.2)
    pytest.fail(f"port {port} did not open within {timeout} s: {stderr_path.read_text()}")


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


@contextmanager
def hello_http_server(tmp_path):
    """Run the server on a free port; yield (process, port, stderr file); always stop it."""
    port = free_port()
    stderr_path = tmp_path / f"server_{port}_stderr.txt"
    with stderr_path.open("w") as stderr_file:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "labs.mcp_hello_server",
                "--transport",
                "streamable-http",
                "--port",
                str(port),
            ],
            stdout=subprocess.DEVNULL,
            stderr=stderr_file,
            cwd=REPO_ROOT,
        )
        try:
            wait_for_port(port, proc, stderr_path)
            yield proc, port, stderr_path
        finally:
            stop(proc)


def tool_call(request_id, name, arguments, meta=None):
    """The JSON-RPC body of a tools/call request; each transport adds its own envelope.

    meta goes into params._meta, which the HTTP transport requires on every request.
    """
    params = {"name": name, "arguments": arguments}
    if meta is not None:
        params["_meta"] = meta
    return {"jsonrpc": "2.0", "id": request_id, "method": "tools/call", "params": params}


# ---- the real MCP server (Story 2.2.5) -----------------------------------------------

# A guess from before 2.4.4: the port opened after 27.5 s and 47.3 s in two runs.
# Since 2.4.4 the server listens before its set-up has finished (not re-measured), so an
# open port does not mean the set-up is done.
REAL_SERVER_START_TIMEOUT = 150


def real_server_processes():
    """Return (pid, command line) for every running `-m eai.mcp.server`, except this process."""
    return find_processes("-m eai.mcp.server")


@contextmanager
def real_http_server(tmp_path, collection=None):
    """Run the real server over streamable-http on a free port; yield (process, port, stderr
    file); always stop it. collection names the Chroma collection (EAI_MCP_COLLECTION)."""
    port = free_port()
    stderr_path = tmp_path / f"real_server_{port}_stderr.txt"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    if collection is not None:
        env["EAI_MCP_COLLECTION"] = collection
    with stderr_path.open("w") as stderr_file:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "eai.mcp.server",
                "--transport",
                "streamable-http",
                "--port",
                str(port),
            ],
            stdout=subprocess.DEVNULL,
            stderr=stderr_file,
            cwd=REPO_ROOT,
            env=env,
        )
        try:
            wait_for_port(port, proc, stderr_path, timeout=REAL_SERVER_START_TIMEOUT)
            yield proc, port, stderr_path
        finally:
            stop(proc)
