"""Records every network address Python code in this process tries to reach (X7, H3).

Start it before importing a framework. It sees Python sockets and name lookups, not
connections opened by native code or by child processes.
"""

import os
import socket
import sys
import time

attempts: list[str] = []


def _record(event: str, args: tuple) -> None:
    if event == "socket.getaddrinfo":
        attempts.append(f"lookup {args[0]}")
    elif event in ("socket.connect", "socket.sendto"):
        attempts.append(f"{event.split('.')[1]} {args[1]}")


def start() -> None:
    sys.addaudithook(_record)


def report(wait_seconds: float = 10) -> None:
    """Waits for background senders, prints the attempts, then proves the watch works."""
    time.sleep(wait_seconds)
    print(f"OUTGOING ATTEMPTS: {len(attempts)}")
    for attempt in dict.fromkeys(attempts):
        print(f"  {attempt}")
    seen = len(attempts)
    with socket.socket() as probe:
        probe.connect_ex(("127.0.0.1", 9))
    print(f"WATCH CHECK: {'works' if len(attempts) > seen else 'FAILED'}")
    prefixes = ("LANGSMITH_", "LANGCHAIN_", "OTEL_", "ENABLE_")
    print(f"TRACING VARIABLES SET: {sorted(k for k in os.environ if k.startswith(prefixes))}")
