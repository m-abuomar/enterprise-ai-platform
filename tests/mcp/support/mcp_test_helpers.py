"""Helpers shared by all the MCP tests: process scan, ports, stop and `tool_call`.

Story 2.1.5, merged in 2.1.6.

The /proc scan exists because the app image has no pgrep or ps (Linux only). The HTTP helpers
start the hello server on a free port.
"""

import os
import socket
import subprocess
import time
from pathlib import Path

import pytest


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


def tool_call(request_id, name, arguments, meta=None):
    """The JSON-RPC body of a tools/call request; each transport adds its own envelope.

    meta goes into params._meta, which the HTTP transport requires on every request.
    """
    params = {"name": name, "arguments": arguments}
    if meta is not None:
        params["_meta"] = meta
    return {"jsonrpc": "2.0", "id": request_id, "method": "tools/call", "params": params}
