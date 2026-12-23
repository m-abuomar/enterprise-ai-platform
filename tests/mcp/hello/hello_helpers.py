"""Helpers for the hello server tests: the process scan and an HTTP server context manager."""

import subprocess
import sys
from contextlib import contextmanager

from tests.mcp.support.mcp_test_helpers import find_processes, free_port, stop, wait_for_port
from tests.support.paths import REPO_ROOT


def hello_server_processes():
    """Return (pid, command line) for every running hello server, except this process."""
    return find_processes("labs.mcp.hello.mcp_hello_server")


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
                "labs.mcp.hello.mcp_hello_server",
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
