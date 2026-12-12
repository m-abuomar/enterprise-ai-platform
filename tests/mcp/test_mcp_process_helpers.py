"""Tests for the /proc scan helper used by the MCP subprocess tests (Story 2.1.5)."""

import subprocess
import sys

from tests.mcp.support.mcp_test_helpers import hello_server_processes, real_server_processes


def test_scan_sees_a_process_whose_command_line_names_the_hello_server():
    known = {pid for pid, _ in hello_server_processes()}
    # A dummy process: the extra argument puts the module name into its command line.
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)", "labs.mcp_hello_server"]
    )
    try:
        new = [pid for pid, _ in hello_server_processes() if pid not in known]
    finally:
        proc.kill()
        proc.wait()

    assert new == [str(proc.pid)]
    assert {pid for pid, _ in hello_server_processes()} == known


def test_scan_sees_a_process_whose_command_line_names_the_real_server():
    known = {pid for pid, _ in real_server_processes()}
    # A dummy process: the extra arguments put "-m eai.mcp.server" into its command line.
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)", "-m", "eai.mcp.server"]
    )
    try:
        new = [pid for pid, _ in real_server_processes() if pid not in known]
    finally:
        proc.kill()
        proc.wait()

    assert new == [str(proc.pid)]
    assert {pid for pid, _ in real_server_processes()} == known
