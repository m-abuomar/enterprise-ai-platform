"""Tests for the /proc scan helper used by the MCP subprocess tests (Story 2.1.5)."""

import subprocess
import sys
import time

from tests.mcp.server.real_server_helpers import real_server_processes


def test_scan_sees_a_process_whose_command_line_names_the_real_server():
    known = {pid for pid, _ in real_server_processes()}
    # A dummy process: the extra arguments put "-m eai.mcp.server" into its command line.
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)", "-m", "eai.mcp.server"]
    )
    try:
        # Popen can return before /proc shows the new command line, so scan until it does.
        deadline = time.monotonic() + 5
        new = []
        while not new and time.monotonic() < deadline:
            new = [pid for pid, _ in real_server_processes() if pid not in known]
    finally:
        proc.kill()
        proc.wait()

    assert new == [str(proc.pid)]
    assert {pid for pid, _ in real_server_processes()} == known
