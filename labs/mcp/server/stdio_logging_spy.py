#!/usr/bin/env python3
"""Logging pass-through for a stdio MCP server (Story 2.4.2 lab, throwaway).

Usage: stdio_logging_spy.py LOGFILE COMMAND [ARGS...]

The host (Goose) starts this script as the server. The script starts the real command as a child
and passes stdin, stdout and stderr through unchanged, and writes one line per event to LOGFILE
with the time since start: each JSON-RPC message in either direction (method, id, params names,
or result/error summary), each stderr line (first 200 characters), end of input from the host,
end of the child's output, a signal received, and the child's exit code. Standard library only.
"""

import json
import os
import signal
import subprocess
import sys
import threading
import time


def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    log_path, command = sys.argv[1], sys.argv[2:]
    started = time.monotonic()
    log_file = open(log_path, "a", buffering=1)
    lock = threading.Lock()

    def emit(message: str) -> None:
        with lock:
            stamp = time.strftime("%H:%M:%S")
            log_file.write(f"{stamp} +{time.monotonic() - started:7.2f}s {message}\n")

    def describe(raw: bytes) -> str:
        text = raw.decode("utf-8", "replace").strip()
        try:
            data = json.loads(text)
        except ValueError:
            return f"not JSON: {text[:120]!r}"
        if not isinstance(data, dict):
            return f"JSON but not an object: {text[:120]!r}"
        if "method" in data:
            params = data.get("params") or {}
            names = sorted(params) if isinstance(params, dict) else "?"
            return f"method={data['method']} id={data.get('id')} params={names}"
        if "error" in data:
            error = data["error"] if isinstance(data["error"], dict) else {}
            error_message = str(error.get("message"))[:120]
            return f"error id={data.get('id')} code={error.get('code')} message={error_message!r}"
        result = data.get("result") or {}
        keys = sorted(result) if isinstance(result, dict) else "?"
        return f"result id={data.get('id')} keys={keys}"

    child = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0
    )
    emit(f"child started pid={child.pid}, command starts with {command[:3]}")

    def on_signal(number, frame):
        emit(f"spy received signal {number}; ending the child")
        child.terminate()

    for name in ("SIGTERM", "SIGHUP", "SIGINT"):
        signal.signal(getattr(signal, name), on_signal)

    def pump_in() -> None:
        for line in iter(sys.stdin.buffer.readline, b""):
            emit("host -> server " + describe(line))
            try:
                child.stdin.write(line)
                child.stdin.flush()
            except OSError as exc:
                emit(f"write to the child failed: {exc}")
                break
        emit("host closed its output (end of input)")
        try:
            child.stdin.close()
        except OSError:
            pass

    def pump_out() -> None:
        for line in iter(child.stdout.readline, b""):
            emit("server -> host " + describe(line))
            try:
                sys.stdout.buffer.write(line)
                sys.stdout.buffer.flush()
            except OSError as exc:
                emit(f"write to the host failed: {exc}")
                break
        emit("child output closed")

    def pump_err() -> None:
        for line in iter(child.stderr.readline, b""):
            emit("server stderr: " + line.decode("utf-8", "replace").rstrip()[:200])
            try:
                sys.stderr.buffer.write(line)
                sys.stderr.buffer.flush()
            except OSError:
                pass

    threads = [
        threading.Thread(target=pump_in, daemon=True),
        threading.Thread(target=pump_out, daemon=True),
        threading.Thread(target=pump_err, daemon=True),
    ]
    for thread in threads:
        thread.start()
    code = child.wait()
    emit(f"child exited with code {code}")
    for thread in threads[1:]:
        thread.join(timeout=2)
    log_file.flush()
    # _exit skips interpreter shutdown: the thread still reading stdin would otherwise abort it
    os._exit(code & 0xFF if code >= 0 else 128 - code)


if __name__ == "__main__":
    main()
