"""Lab script, not a test: send one tools/call to an MCP server over streamable HTTP.

The real client cannot run `search` on its own (it always ends with `ask`), and item 5 of
Story 2.6.2 needs one search by itself. This sends the request the way the real client does:
the headers and the body shape are those in the proxy log of 2026-12-20 (notes, 3d). It
prints the request size so it can be compared with the 310 bytes seen for the real `ask`
request, then the status, the content type, the time taken and the start of the reply.

Standard library only. Run it inside the server's container with the file fed on stdin:
    docker exec -i eai-mcp-lab python - search "<question>" < labs/mcp/client/mcp_raw_call_lab.py
Kept as a record of the 2.6.2 measurement; not part of the package or the tests.
"""

import json
import sys
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:3001/mcp"
VERSION = "2026-07-28"
ARGUMENT_NAME = {"search": "query", "ask": "question"}


def main():
    tool, text = sys.argv[1], sys.argv[2]
    message = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": VERSION,
                "io.modelcontextprotocol/clientInfo": {"name": "mcp", "version": "0.1.0"},
                "io.modelcontextprotocol/clientCapabilities": {},
            },
            "name": tool,
            "arguments": {ARGUMENT_NAME[tool]: text},
        },
    }
    body = json.dumps(message, separators=(",", ":")).encode()
    headers = {
        "content-type": "application/json",
        "accept": "application/json, text/event-stream",
        "mcp-protocol-version": VERSION,
        "mcp-method": "tools/call",
        "mcp-name": tool,
    }
    request = urllib.request.Request(URL, data=body, headers=headers, method="POST")
    print(f"request bytes={len(body)} tool={tool}")
    start = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=300) as reply:
            status, kind, data = reply.status, reply.headers.get("content-type"), reply.read()
    except urllib.error.HTTPError as error:
        status, kind, data = error.code, error.headers.get("content-type"), error.read()
    elapsed = time.monotonic() - start
    print(f"status={status} content-type={kind} bytes={len(data)} elapsed={elapsed:.2f} s")
    print("reply starts:", data[:300])


if __name__ == "__main__":
    main()
