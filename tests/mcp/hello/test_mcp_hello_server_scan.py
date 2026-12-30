"""Tests for the /proc scan helper used by the MCP subprocess tests (Story 2.1.5)."""

import subprocess
import sys
import time

from tests.mcp.hello.hello_helpers import hello_server_processes


def test_scan_sees_a_process_whose_command_line_names_the_hello_server():
    known = {pid for pid, _ in hello_server_processes()}
    # A dummy process: the extra argument puts the module name into its command line.
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)", "labs.mcp.hello.server"]
    )
    try:
        # Popen can return before /proc shows the new command line, so scan until it does.
        deadline = time.monotonic() + 5
        new = []
        while not new and time.monotonic() < deadline:
            new = [pid for pid, _ in hello_server_processes() if pid not in known]
    finally:
        proc.kill()
        proc.wait()

    assert new == [str(proc.pid)]
    assert {pid for pid, _ in hello_server_processes()} == known
