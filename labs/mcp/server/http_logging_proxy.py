"""Lab script, not a test: a logging pass-through proxy for the MCP streamable HTTP endpoint.

It listens on 127.0.0.1 and forwards every request unchanged to the real server on 127.0.0.1.
For each request and reply it prints, and appends to a log file, one short block: the HTTP
method and path, the headers that show which protocol revision a client speaks, the JSON-RPC
method, the names in params, params._meta, the tool name and its arguments for a tool call,
and for the reply the status, content type, size, whether an Mcp-Session-Id came back, and
the error or the keys of the result.

The proxy reads each reply completely before it answers the client, so it does not pass on
a client that gives up early: test an abandoned request against the server directly.

Standard library only. Run it on the host, outside the container:
    python3 http_logging_proxy.py --listen-port 3002 --target-port 3001 --log proxy.log
Point the client at http://127.0.0.1:3002/mcp instead of port 3001. Stop it with Ctrl+C or
with kill on its exact PID.
"""

import argparse
import http.client
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOGGED_HEADERS = (
    "content-type",
    "accept",
    "mcp-protocol-version",
    "mcp-method",
    "mcp-name",
    "mcp-session-id",
    "last-event-id",
    "user-agent",
)
DROP_ON_REQUEST = {
    "host",
    "connection",
    "keep-alive",
    "content-length",
    "accept-encoding",
    "transfer-encoding",
}
DROP_ON_REPLY = {
    "connection",
    "keep-alive",
    "content-length",
    "transfer-encoding",
    "server",
    "date",
}
LOCK = threading.Lock()


def emit(log_path, text):
    stamp = time.strftime("%H:%M:%S")
    with LOCK:
        for line in text.splitlines():
            stamped = f"{stamp} {line}"
            print(stamped, flush=True)
            if log_path:
                with open(log_path, "a", encoding="utf-8") as handle:
                    handle.write(stamped + "\n")


def describe_request(raw):
    try:
        data = json.loads(raw)
    except ValueError:
        return [f"  body is not JSON ({len(raw)} bytes)"]
    lines = []
    for message in data if isinstance(data, list) else [data]:
        if not isinstance(message, dict):
            lines.append(f"  message of type {type(message).__name__}")
            continue
        params = message.get("params")
        params = params if isinstance(params, dict) else {}
        lines.append(
            f"  jsonrpc method={message.get('method')!r} id={message.get('id')!r} "
            f"params={sorted(params)}"
        )
        if "_meta" in params:
            lines.append(f"  params._meta={json.dumps(params['_meta'])[:600]}")
        if message.get("method") == "initialize":
            lines.append(
                f"  initialize protocolVersion={params.get('protocolVersion')!r} "
                f"clientInfo={params.get('clientInfo')!r}"
            )
        if message.get("method") == "tools/call":
            arguments = json.dumps(params.get("arguments"))[:300]
            lines.append(f"  tool={params.get('name')!r} arguments={arguments}")
    return lines


def describe_reply(status, headers, raw):
    names = {key.lower(): value for key, value in headers}
    content_type = names.get("content-type", "")
    session = "yes" if "mcp-session-id" in names else "no"
    lines = [
        (
            f"  reply status={status} content-type={content_type!r} bytes={len(raw)} "
            f"mcp-session-id={session}"
        )
    ]
    if "json" not in content_type:
        lines.append(f"  reply starts: {raw[:300]!r}")
        return lines
    try:
        data = json.loads(raw)
    except ValueError:
        return lines + ["  reply body is not JSON"]
    for item in data if isinstance(data, list) else [data]:
        if not isinstance(item, dict):
            continue
        if "error" in item:
            error = item["error"] if isinstance(item["error"], dict) else {}
            message = str(error.get("message"))[:300]
            lines.append(f"  error code={error.get('code')!r} message={message!r}")
        elif isinstance(item.get("result"), dict):
            result = item["result"]
            lines.append(f"  result keys={sorted(result)} isError={result.get('isError')!r}")
            content = result.get("content")
            if isinstance(content, list) and content and isinstance(content[0], dict):
                lines.append(f"  first content text: {str(content[0].get('text'))[:300]!r}")
    return lines


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    target = ("127.0.0.1", 3001)
    log_path = None
    upstream_timeout = 900.0

    def log_message(self, *args):
        pass

    def forward(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        sent = {key.lower(): value for key, value in self.headers.items()}
        lines = [f"REQUEST {self.command} {self.path} bytes={len(body)}"]
        lines += [f"  header {name}: {sent[name]}" for name in LOGGED_HEADERS if name in sent]
        if body:
            lines += describe_request(body)
        emit(self.log_path, "\n".join(lines))
        headers = {k: v for k, v in self.headers.items() if k.lower() not in DROP_ON_REQUEST}
        headers["Accept-Encoding"] = "identity"
        started = time.monotonic()
        try:
            connection = http.client.HTTPConnection(*self.target, timeout=self.upstream_timeout)
            connection.request(self.command, self.path, body=body or None, headers=headers)
            reply = connection.getresponse()
            raw = reply.read()
            status, reply_headers = reply.status, reply.getheaders()
            connection.close()
        except (OSError, http.client.HTTPException) as exc:
            seconds = time.monotonic() - started
            failure = f"{type(exc).__name__}: {exc}"
            emit(self.log_path, f"  UPSTREAM FAILED after {seconds:.1f} s: {failure}")
            self.send_error(502, "upstream failed")
            return
        seconds = time.monotonic() - started
        summary = describe_reply(status, reply_headers, raw)
        emit(self.log_path, f"REPLY to {self.command} {self.path} after {seconds:.2f} s")
        emit(self.log_path, "\n".join(summary))
        try:
            self.send_response(status)
            for key, value in reply_headers:
                if key.lower() not in DROP_ON_REPLY:
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(raw)
        except OSError as exc:
            emit(self.log_path, f"  CLIENT WENT AWAY: {type(exc).__name__}")

    do_GET = do_POST = do_DELETE = do_PUT = do_HEAD = forward


def main(argv=None):
    parser = argparse.ArgumentParser(description="Logging pass-through proxy (lab script)")
    parser.add_argument("--listen-port", type=int, default=3002)
    parser.add_argument("--target-port", type=int, default=3001)
    parser.add_argument("--log", default=None, help="file the log lines are appended to")
    args = parser.parse_args(argv)
    Proxy.target = ("127.0.0.1", args.target_port)
    Proxy.log_path = args.log
    server = ThreadingHTTPServer(("127.0.0.1", args.listen_port), Proxy)
    server.daemon_threads = True
    emit(
        args.log,
        f"proxy on 127.0.0.1:{args.listen_port} forwards to 127.0.0.1:{args.target_port}",
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
