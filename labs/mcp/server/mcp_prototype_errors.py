"""Lab 2.2.2 error cases through the prototype server (in-memory client). Throwaway.

The empty and missing collection cases use a throwaway collection, removed at the end;
the production collection is only read. Nothing is asserted: it prints what arrives.
"""

import argparse
import asyncio
import os
import sys
import time

from mcp import Client

from labs.mcp.server.mcp_prototype_probe import QUERY, leaves, read
from labs.mcp.server.mcp_server_prototype import _imports, create_server

THROWAWAY = "lab_2_2_2_throwaway"
CASES = ["empty", "missing", "mode_all", "mode_invalid", "answer_invalid_mode", "llm"]
DEFAULT_CASES = CASES[:-1]
READS = (
    "eai://sources",
    "eai://chunks",
    "eai://sources/type/primary",
    "eai://sources/source/x.md",
    "eai://chunks/source/x.md",
    "eai://chunks/chunk/nosuchid",
)


def chroma_client():
    import chromadb

    from eai.settings import DeploymentSettings

    dep = DeploymentSettings()
    return chromadb.HttpClient(host=dep.chroma_host, port=dep.chroma_port)


def exists(chroma, name):
    try:
        chroma.get_collection(name)
        return True
    except Exception:  # noqa: BLE001 - any failure means "not readable as a collection"
        return False


def drop(chroma):
    assert THROWAWAY != "capstone_docs"
    try:
        chroma.delete_collection(THROWAWAY)
    except Exception:  # noqa: BLE001 - already gone is fine
        pass


async def tool(client, name, arguments):
    start = time.perf_counter()
    try:
        res = await client.call_tool(name, arguments)
    except Exception as exc:  # noqa: BLE001 - the point is to see what arrives
        print(f"  {name} -> raised {type(exc).__name__}: {exc!r}")
        return
    text = res.content[0].text if res.content else ""
    print(f"  {name} -> is_error={res.is_error} {time.perf_counter() - start:.2f} s")
    print(f"    text[:600]: {text[:600]!r}")


async def calls_on(server):
    async with Client(server) as c:
        await tool(c, "search", {"query": QUERY})
        await tool(c, "ask", {"question": QUERY})
        for uri in READS:
            await read(c, uri)


async def case_empty():
    await calls_on(create_server(THROWAWAY))


async def case_missing(chroma):
    server = create_server(THROWAWAY)
    chroma.delete_collection(THROWAWAY)
    print("  throwaway collection deleted under the running server")
    await calls_on(server)


async def case_mode_all():
    server = create_server(mode="all", reranker=False)
    async with Client(server) as c:
        await tool(c, "ask", {"question": QUERY})


def case_mode_invalid():
    try:
        create_server(mode="bogus")
    except Exception as exc:  # noqa: BLE001 - the point is to see what is raised
        print(f"  create_server(mode='bogus') raised {type(exc).__name__}: {str(exc)[:400]!r}")
    else:
        print("  create_server(mode='bogus') did not raise")


def case_answer_invalid_mode(chroma):
    from eai.vector_db.adapters.chroma import DEFAULT_COLLECTION

    chroma.get_collection(DEFAULT_COLLECTION)  # raises if missing, creates nothing
    m = _imports()
    config = m["apply_config_overrides"](m["AppConfig"].load())
    embedder = m["get_embedding_provider_from_config"](config)
    adapter = m["get_adapter"](config.vector_db, embedder)
    adapter.connect()
    llm = m["get_llm_provider_from_config"](config)
    try:
        m["answer_question"](adapter, llm, QUERY, mode="bogus", config=config)
    except Exception as exc:  # noqa: BLE001 - the point is to see what is raised
        print(f"  answer_question(mode='bogus') raised {type(exc).__name__}: {str(exc)[:400]!r}")
    else:
        print("  answer_question(mode='bogus') did not raise")


async def case_llm():
    print("  OLLAMA_HOST in this process:", os.environ.get("OLLAMA_HOST"))
    server = create_server()
    async with Client(server) as c:
        await tool(c, "ask", {"question": QUERY})


def run_case(name, chroma):
    if name == "empty":
        asyncio.run(case_empty())
    elif name == "missing":
        asyncio.run(case_missing(chroma))
    elif name == "mode_all":
        asyncio.run(case_mode_all())
    elif name == "mode_invalid":
        case_mode_invalid()
    elif name == "answer_invalid_mode":
        case_answer_invalid_mode(chroma)
    elif name == "llm":
        asyncio.run(case_llm())


def main():
    parser = argparse.ArgumentParser(description="Lab 2.2.2 error cases")
    parser.add_argument("--cases", nargs="*", choices=CASES, default=DEFAULT_CASES)
    args = parser.parse_args()
    chroma = chroma_client()
    if exists(chroma, THROWAWAY):
        print(f"REFUSED: collection {THROWAWAY} already exists; remove it by hand first")
        sys.exit(2)
    try:
        for name in args.cases:
            print(f"== case: {name} ==")
            start = time.perf_counter()
            try:
                run_case(name, chroma)
            except Exception as exc:  # noqa: BLE001 - print what actually escaped
                print(f"  FAILED: {type(exc).__name__}")
                for leaf in leaves(exc):
                    print(f"    leaf: {type(leaf).__name__}: {str(leaf)[:400]!r}")
            finally:
                drop(chroma)
            print(f"  case time: {time.perf_counter() - start:.1f} s")
    finally:
        drop(chroma)
        print("throwaway removed:", not exists(chroma, THROWAWAY))


if __name__ == "__main__":
    main()
