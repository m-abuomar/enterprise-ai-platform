"""Process scan helper for the MCP subprocess tests (Story 2.1.5).

Reads /proc (Linux only), because the app image has no pgrep or ps.
"""

import os
from pathlib import Path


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
