"""The real MCP server tests' helpers: process scan, timeouts and an HTTP server manager."""

import os
import subprocess
import sys
from contextlib import contextmanager

from tests.mcp.support.mcp_test_helpers import find_processes, free_port, stop, wait_for_port
from tests.support.paths import REPO_ROOT

TIMEOUT_SECONDS = 300  # a guess: one real server start is 30 to 50 s


# ---- the real MCP server (Story 2.2.5) -----------------------------------------------

# A guess from before 2.4.4: the port opened after 27.5 s and 47.3 s in two runs.
# Since 2.4.4 the server listens before its set-up has finished (not re-measured), so an
# open port does not mean the set-up is done.
REAL_SERVER_START_TIMEOUT = 150


def real_server_processes():
    """Return (pid, command line) for every running `-m eai.mcp.server`, except this process."""
    return find_processes("-m eai.mcp.server")


@contextmanager
def real_http_server(tmp_path, collection=None, host=None, extra_args=None):
    """Run the real server over streamable-http on a free port; yield (process, port, stderr
    file); always stop it. collection names the Chroma collection (EAI_MCP_COLLECTION).
    host is passed as --host; None leaves the server's default (127.0.0.1). extra_args is a
    list of further command line arguments for the server."""
    port = free_port()
    stderr_path = tmp_path / f"real_server_{port}_stderr.txt"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    if collection is not None:
        env["EAI_MCP_COLLECTION"] = collection
    command = [
        sys.executable,
        "-m",
        "eai.mcp.server",
        "--transport",
        "streamable-http",
        "--port",
        str(port),
    ]
    if host is not None:
        command += ["--host", host]
    command += list(extra_args or [])
    with stderr_path.open("w") as stderr_file:
        proc = subprocess.Popen(
            command,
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
