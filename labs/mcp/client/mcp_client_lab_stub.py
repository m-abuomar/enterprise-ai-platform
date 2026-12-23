"""Throwaway lab for Story 2.3.2, part 4: ask without Ollama, with a stub on OLLAMA_HOST.

Starts a small HTTP stub in this process that answers Ollama's chat request with a fixed
text, starts the real MCP server over stdio on the lab collection with OLLAMA_HOST pointing
at the stub, and calls ask twice. Prints the timings, whether the answer is the stub's text,
and what the stub received (path, model, options, prompt length).
Prints lines that start with "LAB ". Single run; nothing here is merged.

Run from the host:
  docker compose exec -T -e PYTHONPATH=/app/src:/app app \\
      python labs/mcp/client/mcp_client_lab_stub.py
"""

import asyncio
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from eai.mcp.client.consumer import exception_leaves
from labs.mcp.client.mcp_client_lab import (
    LAB_COLLECTION,
    SRC,
    build_lab_collection,
    chroma_client,
    collection_names,
    production_counts,
    say,
    timed,
)
from tests.mcp.server.mcp_server_fixture import QUESTION
from tests.mcp.server.real_server_helpers import real_server_processes

STUB_ANSWER = "STUB ANSWER from the lab"
ASK = {"question": QUESTION, "k": 2, "doc_type": "primary"}
OVERALL_TIMEOUT = 600  # a guess, only so a hang ends
REQUESTS = []


class Stub(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        REQUESTS.append((self.path, self.rfile.read(length)))
        payload = json.dumps(
            {
                "model": "stub",
                "created_at": "2026-01-01T00:00:00Z",
                "message": {"role": "assistant", "content": STUB_ANSWER},
                "done": True,
                "done_reason": "stop",
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


def show_requests():
    say(f"stub received {len(REQUESTS)} request(s)")
    for path, body in REQUESTS:
        data = json.loads(body)
        messages = data.get("messages", [])
        say(
            f"stub request: path={path} model={data.get('model')!r} stream={data.get('stream')!r} "
            f"keep_alive={data.get('keep_alive')!r} options={data.get('options')!r}"
        )
        say(
            f"stub request: keys={sorted(data)} messages={len(messages)} "
            f"prompt_chars={sum(len(m.get('content', '')) for m in messages)}"
        )


async def scenario(port):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "eai.mcp.server"],
        env={
            **os.environ,
            "PYTHONPATH": str(SRC),
            "EAI_MCP_COLLECTION": LAB_COLLECTION,
            "OLLAMA_HOST": f"http://127.0.0.1:{port}",
        },
    )
    start = time.perf_counter()
    async with Client(stdio_client(params)) as client:
        say(f"client entered after {time.perf_counter() - start:.2f} s")
        for label in ("ask 1 (stub model)", "ask 2 (stub model, second call)"):
            result = await timed(label, client.call_tool("ask", ASK))
            answer = (result.structured_content or {}).get("answer")
            say(f"{label}: answer equals the stub text: {answer == STUB_ANSWER}")
    say(f"client block took {time.perf_counter() - start:.2f} s")
    show_requests()


def main():
    client = chroma_client()
    if LAB_COLLECTION in collection_names(client):
        say(f"{LAB_COLLECTION} already exists; refusing to run (not created by this script)")
        return 2
    before = production_counts(client)
    say(f"production before: total={before[0]} primary={before[1]}")
    procs_before = real_server_processes()
    stub = HTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    say(f"stub listening on a free local port ({stub.server_address[1]})")
    status = 0
    try:
        build_lab_collection()
        asyncio.run(asyncio.wait_for(scenario(stub.server_address[1]), OVERALL_TIMEOUT))
    except TimeoutError:
        say(f"timed out after {OVERALL_TIMEOUT} s (overall guard, not an SDK limit)")
        status = 1
    except Exception as exc:
        for leaf in exception_leaves(exc):
            say(f"failed: {type(leaf).__name__}: {leaf}")
        status = 1
    finally:
        stub.shutdown()
        time.sleep(5)
        say(f"leftover server processes: {real_server_processes() != procs_before}")
        try:
            client.delete_collection(LAB_COLLECTION)
        except Exception as exc:
            say(f"could not delete {LAB_COLLECTION}: {type(exc).__name__}: {exc}")
        say(f"collections after: {collection_names(client)}")
        after = production_counts(client)
        say(f"production after: total={after[0]} primary={after[1]} same={before == after}")
    say("DONE" if status == 0 else f"ENDED with status {status}")
    return status


if __name__ == "__main__":
    sys.exit(main())
