"""Subprocess tests for the hello MCP server over real transports (Story 2.1.5).

The server runs as a child process. Process checks read /proc (Linux only), because
the app image has no pgrep or ps.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

MESSAGES = [
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        },
    },
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "add", "arguments": {"a": 1, "b": 2}},
    },
    {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {"name": "fail", "arguments": {}},
    },
]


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


def test_stdio_stdout_carries_only_protocol_messages(tmp_path):
    before = hello_server_processes()
    stderr_path = tmp_path / "server_stderr.txt"
    with stderr_path.open("w") as stderr_file:
        proc = subprocess.Popen(
            [sys.executable, "-m", "labs.mcp_hello_server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr_file,
            text=True,
            cwd=REPO_ROOT,
        )
        watchdog = threading.Timer(15, proc.kill)
        watchdog.start()
        try:
            for message in MESSAGES:
                proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()

            # Wait for the three replies before closing stdin: closing early can cut a call short.
            lines = []
            while len(lines) < 3:
                line = proc.stdout.readline()
                assert line != "", f"stdout closed after {len(lines)} reply lines"
                lines.append(line)
            proc.stdin.close()
            lines.extend(proc.stdout.read().splitlines())
            exit_code = proc.wait(timeout=10)
        finally:
            watchdog.cancel()
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    # Every stdout line must be a JSON-RPC message; json.loads raises on a stray line.
    replies = [json.loads(line) for line in lines]
    assert all(reply["jsonrpc"] == "2.0" for reply in replies)
    assert sorted(reply["id"] for reply in replies) == [1, 2, 3]

    by_id = {reply["id"]: reply["result"] for reply in replies}
    assert by_id[2]["isError"] is False
    assert by_id[2]["structuredContent"] == {"result": 3}
    assert by_id[3]["isError"] is True

    assert exit_code == 0
    assert "starting transport=stdio" in stderr_path.read_text()
    assert hello_server_processes() == before
