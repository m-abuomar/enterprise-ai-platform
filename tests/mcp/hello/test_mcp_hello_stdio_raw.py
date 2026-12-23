"""Raw JSON-RPC over stdio for the hello MCP server: no SDK client in between (Story 2.1.5).

The server runs as a child process and the test writes the requests itself. Process checks
read /proc (Linux only), because the app image has no pgrep or ps. The HTTP counterpart is
test_mcp_hello_http_raw.py.
"""

import json
import subprocess
import sys
import threading

from tests.mcp.hello.hello_helpers import hello_server_processes
from tests.mcp.support.mcp_test_helpers import tool_call
from tests.support.paths import REPO_ROOT

# Legacy-style handshake: the stdio test uses it, the stateless HTTP path does not.
HANDSHAKE = [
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
]
MESSAGES = HANDSHAKE + [
    tool_call(2, "add", {"a": 1, "b": 2}),
    tool_call(3, "fail", {}),
]


def test_stdio_stdout_carries_only_protocol_messages(tmp_path):
    before = hello_server_processes()
    stderr_path = tmp_path / "server_stderr.txt"
    with stderr_path.open("w") as stderr_file:
        proc = subprocess.Popen(
            [sys.executable, "-m", "labs.mcp.hello.mcp_hello_server"],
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
