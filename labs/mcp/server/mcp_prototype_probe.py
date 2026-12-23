"""Lab 2.2.2 probe: reads the prototype server through the SDK client. Throwaway.

Backends: memory (server object in this process), stdio (the SDK starts the server as a
subprocess) and http (this script starts the server on a free port). Same reads on each.
Reads only: nothing is written to the index. Everything is printed, nothing asserted.
"""

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

from mcp import Client, MCPError, StdioServerParameters
from mcp.client.stdio import stdio_client

from labs.mcp.server.mcp_server_prototype import TIMINGS, create_server

QUERY = "How does Docker Compose handle container restarts?"
SERVER_MODULE = "labs.mcp.server.mcp_server_prototype"


def text_of(res):
    return res.content[0].text if res.content else ""


def payload(res):
    sc = getattr(res, "structured_content", None)
    if sc is not None:
        return sc
    try:
        return json.loads(text_of(res))
    except ValueError:
        return None


def hits_of(res):
    p = payload(res)
    if isinstance(p, dict) and isinstance(p.get("result"), list):
        return p["result"]
    if isinstance(p, list):
        return p
    if len(res.content) > 1:
        try:
            return [json.loads(b.text) for b in res.content]
        except (ValueError, AttributeError):
            return None
    return None


def leaves(exc):
    inner = getattr(exc, "exceptions", None)
    if inner:
        for e in inner:
            yield from leaves(e)
    else:
        yield exc


def server_processes():
    """PIDs whose command line names the server module (the image has no pgrep or ps)."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if SERVER_MODULE in cmd:
            found.append(int(entry))
    return found


def free_port():
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def port_is_open(port):
    import socket

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


async def read(client, uri):
    start = time.perf_counter()
    try:
        res = await client.read_resource(uri)
    except MCPError as exc:
        print(
            f"  {uri} -> MCPError code={getattr(exc, 'code', None)} "
            f"message={getattr(exc, 'message', None)!r}"
        )
        return None
    except Exception as exc:  # noqa: BLE001 - the point is to see what arrives
        print(f"  {uri} -> raised {type(exc).__name__}: {exc!r}")
        return None
    secs = time.perf_counter() - start
    text = res.contents[0].text
    mime = getattr(res.contents[0], "mime_type", None)
    print(f"  {uri} -> {len(text.encode('utf-8'))} bytes, {secs:.3f} s, mime={mime}")
    return text


async def call(client, name, arguments):
    start = time.perf_counter()
    try:
        res = await client.call_tool(name, arguments)
    except Exception as exc:  # noqa: BLE001 - the point is to see what arrives
        print(f"  {name} {arguments} -> raised {type(exc).__name__}: {exc!r}")
        return None
    secs = time.perf_counter() - start
    total = sum(len(getattr(b, "text", "").encode("utf-8")) for b in res.content)
    print(
        f"  {name} {arguments} -> is_error={res.is_error} blocks={len(res.content)} "
        f"text_bytes={total} {secs:.3f} s"
    )
    print(f"    first block: {text_of(res)[:200]!r}")
    sc = getattr(res, "structured_content", None)
    print(f"    structured_content: {type(sc).__name__ if sc is not None else None}")
    return res


async def exercise(client, args, started):
    info = client.server_info
    print("server_info:", getattr(info, "name", None), getattr(info, "version", None))
    tools = await client.list_tools()
    print(f"time from start to first list_tools: {time.perf_counter() - started:.2f} s")
    print("tools:", [t.name for t in tools.tools])
    resources = (await client.list_resources()).resources
    templates = (await client.list_resource_templates()).resource_templates
    print("resources:", [str(r.uri) for r in resources])
    print("templates:", [t.uri_template for t in templates])

    print("== search (first call pays any lazy model load) ==")
    res1 = await call(client, "search", {"query": QUERY, "k": 5})
    res2 = await call(client, "search", {"query": QUERY, "k": 5})
    for label, res in (("cold", res1), ("warm", res2)):
        hits = hits_of(res) if res else None
        print(f"    {label}: hits parsed={None if hits is None else len(hits)}")
        if hits:
            print("    ", [(h["source"], h["chunk_index"], round(h["distance"], 3)) for h in hits])
    await call(client, "search", {"query": QUERY, "k": 5, "doc_type": "primary"})

    print("== resources, real values ==")
    sources_text = await read(client, "eai://sources")
    await read(client, "eai://sources/type/primary")
    await read(client, "eai://sources/type/meta")
    chunks_text = await read(client, "eai://chunks")
    primary_text = await read(client, "eai://chunks/type/primary")
    meta_text = await read(client, "eai://chunks/type/meta")
    for label, text in (
        ("sources", sources_text),
        ("chunks", chunks_text),
        ("type/primary", primary_text),
        ("type/meta", meta_text),
    ):
        print(f"  items in {label}: {len(json.loads(text)) if text else None}")

    qsrc = None
    if sources_text and primary_text:
        sources = json.loads(sources_text)
        src = next((s["source"] for s in sources if s["doc_type"] == "primary"), None)
        src = src or sources[0]["source"]
        qsrc = quote(src, safe="")
        print(f"  real source used: {src}")
        by_src_text = await read(client, f"eai://chunks/source/{qsrc}")
        rows = json.loads(by_src_text) if by_src_text else []
        if rows:
            last = rows[-1]
            idx, cid = last["chunk_index"], last["id"]
            print(f"  chunks in source: {len(rows)}; last index={idx}; id={cid}")
            info_text = await read(client, f"eai://sources/source/{qsrc}")
            if info_text:
                info = json.loads(info_text)
                print("  source info:", info)
                print("  chunk_count matches the chunk list:", info["chunk_count"] == len(rows))
            t = await read(client, f"eai://chunks/source/{qsrc}/{idx}")
            print("  by-index id matches last row:", bool(t) and json.loads(t)["id"] == cid)
            for label, form in (("raw id", cid), ("percent-encoded id", quote(cid, safe=""))):
                print(f"  by-id with {label}:")
                t = await read(client, f"eai://chunks/chunk/{form}")
                print("    id round trip:", bool(t) and json.loads(t)["id"] == cid)

    print("== error cases ==")
    await read(client, "eai://sources/type/bogus")
    await read(client, "eai://sources/bogus")
    await read(client, "eai://sources/source")
    await read(client, "eai://sources/source/no-such-file.md")
    await read(client, "eai://chunks/type/bogus")
    await read(client, "eai://chunks/source/no-such-file.md")
    if qsrc:
        await read(client, f"eai://chunks/source/{qsrc}/abc")
        await read(client, f"eai://chunks/source/{qsrc}/99999")
    await read(client, "eai://chunks/chunk/nosuchid")
    await call(client, "search", {"query": QUERY, "doc_type": "bogus"})
    await call(client, "search", {"query": QUERY, "k": 0})

    if not args.skip_ask:
        print("== ask vs search, same query, doc_type primary ==")
        s = await call(client, "search", {"query": QUERY, "k": 5, "doc_type": "primary"})
        a = await call(client, "ask", {"question": QUERY, "doc_type": "primary"})
        hits = hits_of(s) if s else None
        ans = payload(a) if a else None
        if hits and isinstance(ans, dict):
            print("  search sources:", [h["source"] for h in hits])
            print("  ask sources:   ", ans.get("sources"))
            print("  same set:", set(h["source"] for h in hits) == set(ans.get("sources", [])))
            print("  same order:", [h["source"] for h in hits] == ans.get("sources"))
            print("  answer[:300]:", str(ans.get("answer"))[:300])


async def run_memory(args):
    start = time.perf_counter()
    server = create_server()
    print(f"setup total (create_server): {time.perf_counter() - start:.2f} s")
    print("setup pieces (s):", {k: round(v, 2) for k, v in TIMINGS.items()})
    async with Client(server) as client:
        await exercise(client, args, start)


async def run_stdio(args):
    # The SDK's stdio client may pass the child a reduced environment, so pass everything
    # (CHROMA_HOST, HF_HOME and so on).
    params = StdioServerParameters(
        command=sys.executable, args=["-m", SERVER_MODULE], env=dict(os.environ)
    )
    start = time.perf_counter()
    async with Client(stdio_client(params)) as client:
        await exercise(client, args, start)
    time.sleep(1)
    print("leftover server processes after the client closed:", server_processes())


async def run_http(args):
    port = free_port()
    err_path = Path(tempfile.gettempdir()) / f"proto_http_{port}.err"
    start = time.perf_counter()
    with err_path.open("w") as err:
        proc = subprocess.Popen(
            [sys.executable, "-m", SERVER_MODULE, "--transport", "streamable-http"]
            + ["--port", str(port)],
            stdout=subprocess.DEVNULL,
            stderr=err,
        )
        try:
            deadline = time.time() + 300
            while not port_is_open(port):
                if proc.poll() is not None:
                    raise RuntimeError(f"server exited early with {proc.returncode}")
                if time.time() > deadline:
                    raise RuntimeError("port did not open within 300 s")
                time.sleep(0.2)
            print(f"time until the port opened: {time.perf_counter() - start:.2f} s")
            async with Client(f"http://127.0.0.1:{port}/mcp") as client:
                await exercise(client, args, start)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            print("server exit code:", proc.returncode, "; port still open:", port_is_open(port))
    lines = [ln for ln in err_path.read_text().splitlines() if "setup" in ln]
    print("server setup lines from its stderr:")
    for ln in lines:
        print("  ", ln)
    time.sleep(1)
    print("leftover server processes after stop:", server_processes())
    err_path.unlink()


RUNNERS = {"memory": run_memory, "stdio": run_stdio, "http": run_http}


def main():
    parser = argparse.ArgumentParser(description="Lab 2.2.2 probe")
    parser.add_argument("--backend", choices=sorted(RUNNERS), default="memory")
    parser.add_argument("--skip-ask", action="store_true", help="do not call ask (needs Ollama)")
    args = parser.parse_args()
    try:
        asyncio.run(RUNNERS[args.backend](args))
    except Exception as exc:  # noqa: BLE001 - print what actually escaped
        print(f"FAILED on backend {args.backend}: {type(exc).__name__}")
        for leaf in leaves(exc):
            print(f"  leaf: {type(leaf).__name__}: {leaf!r}")
        sys.exit(1)


if __name__ == "__main__":
    main()
