"""Throwaway lab for Story 2.3.2, part 3: can llama3.2 choose and call the MCP tools itself?

Starts the real server over stdio on the lab collection, hands the server's two tool
definitions (name, description, input schema from list_tools) to llama3.2 through Ollama's
chat interface (temperature 0, no system prompt), and asks four questions. For each: did the
model return a tool call, which tool, with which arguments. A search call is executed through
the MCP client and its result is given back to the model once. An ask call is NOT executed
(about 80 s, already measured); only the choice is recorded.
Prints lines that start with "LAB ". Single run; nothing here is merged.

Run from the host:
  docker compose exec -T -e PYTHONPATH=/app/src:/app app \\
      python labs/mcp/client/mcp_client_lab_tools.py
"""

import asyncio
import json
import os
import sys
import time

import ollama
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
)
from tests.mcp.server.real_server_helpers import real_server_processes

MODEL = "llama3.2"
QUESTIONS = [
    ("Q1 lookup", "What do my notes say about creating a venv inside the Dev Container?"),
    ("Q2 fact", "How big is Jupiter compared with the other planets?"),
    ("Q3 raw chunks", "Show me the raw chunks about tomato sauce. I do not want a written answer."),
    ("Q4 no tool", "What is 17 times 3?"),
]
OVERALL_TIMEOUT = 900  # a guess, only so a hang ends


def to_ollama_tools(listed):
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.input_schema,
            },
        }
        for tool in listed.tools
    ]


async def chat(llm, messages, tools):
    return await asyncio.to_thread(
        lambda: llm.chat(model=MODEL, messages=messages, tools=tools, options={"temperature": 0})
    )


async def one(label, question, tools, schemas, session, llm):
    messages = [{"role": "user", "content": question}]
    start = time.perf_counter()
    response = await chat(llm, messages, tools)
    message = response.message
    calls = message.tool_calls or []
    say(f"{label}: first model call {time.perf_counter() - start:.2f} s, tool_calls={len(calls)}")
    say(f"{label}: content {(message.content or '')[:150]!r}")
    if not calls:
        return
    name = calls[0].function.name
    args = dict(calls[0].function.arguments)
    known = sorted(schemas.get(name, {}))
    unknown = sorted(set(args) - set(known)) if name in schemas else "n/a"
    say(f"{label}: model chose {name!r} args={args!r} unknown_args={unknown}")
    if name not in schemas:
        say(f"{label}: not a tool of the server; not executed")
        return
    if name == "ask":
        say(f"{label}: ask not executed (about 80 s, already measured)")
        return
    start = time.perf_counter()
    result = await session.call_tool(name, args)
    elapsed = time.perf_counter() - start
    say(f"{label}: {name} is_error={result.is_error} {elapsed:.2f} s blocks={len(result.content)}")
    text = "\n".join(getattr(block, "text", "") for block in result.content)
    if result.is_error:
        say(f"{label}: error text {text[:200]!r}")
        return
    messages += [message, {"role": "tool", "tool_name": name, "content": text}]
    start = time.perf_counter()
    final = await chat(llm, messages, tools)
    say(f"{label}: second model call {time.perf_counter() - start:.2f} s")
    say(f"{label}: final tool_calls={len(final.message.tool_calls or [])}")
    say(f"{label}: final content {(final.message.content or '')[:300]!r}")


async def scenario():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "eai.mcp.server"],
        env={**os.environ, "PYTHONPATH": str(SRC), "EAI_MCP_COLLECTION": LAB_COLLECTION},
    )
    llm = ollama.Client()
    start = time.perf_counter()
    async with Client(stdio_client(params)) as session:
        say(f"client entered after {time.perf_counter() - start:.2f} s")
        listed = await session.list_tools()
        tools = to_ollama_tools(listed)
        say(f"tools handed to the model: {len(tools)}, {len(json.dumps(tools))} characters of JSON")
        schemas = {t.name: (t.input_schema or {}).get("properties", {}) for t in listed.tools}
        for label, question in QUESTIONS:
            try:
                await one(label, question, tools, schemas, session, llm)
            except Exception as exc:
                for leaf in exception_leaves(exc):
                    say(f"{label}: failed: {type(leaf).__name__}: {str(leaf)[:300]}")
    say(f"client block took {time.perf_counter() - start:.2f} s")


def main():
    client = chroma_client()
    if LAB_COLLECTION in collection_names(client):
        say(f"{LAB_COLLECTION} already exists; refusing to run (not created by this script)")
        return 2
    before = production_counts(client)
    say(f"production before: total={before[0]} primary={before[1]}")
    procs_before = real_server_processes()
    status = 0
    try:
        build_lab_collection()
        asyncio.run(asyncio.wait_for(scenario(), OVERALL_TIMEOUT))
    except TimeoutError:
        say(f"timed out after {OVERALL_TIMEOUT} s (overall guard, not an SDK limit)")
        status = 1
    except Exception as exc:
        for leaf in exception_leaves(exc):
            say(f"failed: {type(leaf).__name__}: {leaf}")
        status = 1
    finally:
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
