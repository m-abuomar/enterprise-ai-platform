"""Smoke test for labs/mcp/hello/mcp_hello_client.py in stdio mode (Story 2.1.7).

The client is a script that starts the hello server itself and prints four lines. The test runs
it as a subprocess from the repo root and checks the exit code and the exact stdout lines.
Stderr is not asserted: it carries the server's startup log and the traceback of the `fail`
tool, which is expected. URL mode is not covered (it needs a running server).
"""

import subprocess
import sys

from tests.mcp.hello.hello_helpers import hello_server_processes
from tests.support.paths import REPO_ROOT


def test_stdio_mode_prints_the_four_results_and_exits_cleanly():
    before = hello_server_processes()
    proc = subprocess.run(
        [sys.executable, "-m", "labs.mcp.hello.mcp_hello_client", "--mode", "stdio"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert proc.stdout.splitlines() == [
        "tools: ['add', 'fail']",
        "add(1, 2): {'result': 3} is_error = False",
        "fail(): Error executing tool fail is_error = True",
        "greeting://world: Hello, world!",
    ]
    assert hello_server_processes() == before
