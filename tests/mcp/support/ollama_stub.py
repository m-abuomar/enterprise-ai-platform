"""A stub of Ollama's chat endpoint, for tests that need a model answer without a model (2.3.4).

ollama_stub() starts an HTTP server on a free local port in a thread and yields
(url, requests). Point OLLAMA_HOST at the url; every POST is answered with STUB_ANSWER in the
shape the `ollama` client expects, and (path, parsed JSON body) is appended to requests.
The server is always shut down when the block ends.
"""

import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

STUB_ANSWER = "STUB ANSWER: a fixed text that does not depend on any model"


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        self.server.requests.append((self.path, body))
        time.sleep(self.server.delay)
        payload = json.dumps(
            {
                "model": body.get("model", "stub"),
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


@contextmanager
def ollama_stub(delay=0.0):
    """Yield (url, requests); requests is a list of (path, body) in arrival order.

    delay is the seconds each answer is held back after the request has been recorded.
    The server handles one request at a time, so shutting it down waits for a held
    answer to end."""
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    server.requests = []
    server.delay = delay
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", server.requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
