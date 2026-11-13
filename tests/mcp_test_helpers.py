"""Shared helpers for the MCP hello-server tests (Story 2.1.5, merged in 2.1.6).

The /proc scan exists because the app image has no pgrep or ps (Linux only). The HTTP helpers
start the hello server on a free port. leaf_exceptions flattens an exception group.
"""

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def hello_server_processes():
    """Return (pid, command line) for every running hello server, except this process."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        command = raw.replace(b"\0", b" ").decode(errors="replace")
        if "labs.mcp_hello_server" in command:
            found.append((entry.name, command))
    return found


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


def leaf_exceptions(exc):
    if hasattr(exc, "exceptions"):  # an exception group; the built-in name needs ruff target 3.11
        for sub in exc.exceptions:
            yield from leaf_exceptions(sub)
    else:
        yield exc


def tool_call(request_id, name, arguments, meta=None):
    """The JSON-RPC body of a tools/call request; each transport adds its own envelope.

    meta goes into params._meta, which the HTTP transport requires on every request.
    """
    params = {"name": name, "arguments": arguments}
    if meta is not None:
        params["_meta"] = meta
    return {"jsonrpc": "2.0", "id": request_id, "method": "tools/call", "params": params}


# ---- the real MCP server (Story 2.2.5) -----------------------------------------------

REAL_SERVER_START_TIMEOUT = 150  # a guess: the port opened after 27.5 s and 47.3 s in two runs


def real_server_processes():
    """Return (pid, command line) for every running `-m eai.mcp_server`, except this process."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        command = raw.replace(b"\0", b" ").decode(errors="replace")
        if "-m eai.mcp_server" in command:
            found.append((entry.name, command))
    return found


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
                "eai.mcp_server",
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
