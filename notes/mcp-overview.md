# MCP protocol fundamentals (Story 2.1)

## Summary
- The Model Context Protocol (MCP) lets an application expose tools, resources and prompts to any MCP host through one JSON-RPC based protocol.
- Current stable spec revision: 2026-07-28. It is stateless: there is no `initialize` handshake and no protocol-level session. Every request carries its protocol version and client capabilities in `_meta`.
- Official Python SDK: the v2 line (`pip install "mcp[cli]"` installs 2.x). Its docs state Python 3.11 or newer.
- 2.1.1 is study only: nothing was installed and no code changed.

## Concepts

### Requests and discovery
- Each request carries `_meta` keys: `io.modelcontextprotocol/protocolVersion`, `io.modelcontextprotocol/clientCapabilities`, and optionally `io.modelcontextprotocol/clientInfo`.
- `server/discover` is mandatory for servers. It returns supported versions, capabilities, optional instructions, and the server identity (in the result `_meta`). Clients may call it first but do not have to.
- A version the server does not support returns `UnsupportedProtocolVersionError` (code -32022). The range -32020 to -32099 is reserved for the spec.
- A missing resource now returns -32602 (Invalid Params); it was -32002.
- Every result carries `resultType`: `complete`, or `input_required` for a multi round-trip request.
- List and read results carry `ttlMs` and `cacheScope` so clients can cache.

### Transports
- stdio: the host starts the server as a subprocess. Stdout carries the protocol, so logs must go to stderr.
- Streamable HTTP: no `Mcp-Session-Id`, an `Mcp-Method` header on POST requests, and no stream resumability.
- HTTP+SSE is deprecated.

### Primitives
- Tool: an action the model can invoke, possibly with side effects.
- Resource: data addressed by a URI, provided to the model as context.
- Prompt: a reusable, parameterised template that a user or application selects.

### Other changes in this revision
- Multi round-trip requests replace server-initiated requests.
- Change notifications are opt-in through `subscriptions/listen`.
- Roots, Sampling and Logging are deprecated and are not used in this project.

### Old versus new
| Topic | 2025-11-25 | 2026-07-28 |
|---|---|---|
| Start of a connection | `initialize` handshake | none; `_meta` on each request |
| Sessions | `Mcp-Session-Id` | removed |
| Resource not found | -32002 | -32602 |
| Server-initiated requests | separate requests | multi round-trip pattern |
| Stream resumability | `Last-Event-ID` | removed |

### Message flow for a tool call
1. The client sends `tools/list` with the version and capabilities in `_meta`.
2. The server replies with `resultType: complete`, the tools (name, description, input schema) and cache hints.
3. The client sends `tools/call` with the tool name and arguments.
4. The server replies with the tool result.

## Decisions
Provisional; each is confirmed or changed in 2.1.2.
- SDK: the v2 line, because it targets the current spec and Python 3.12 meets its 3.11 minimum.
- Transports: stdio for local development and tests; Streamable HTTP later for the OCI VM; HTTP+SSE not used.
- Not used: Roots, Sampling and Logging (deprecated).
- Candidates to expose in Story 2.2 (not decided): a tool that answers a question through the existing pipeline, a retrieval-only search tool, and a resource describing the index.

## Open Questions
- Does the installed SDK version support everything read here?
- How does the SDK report a failing tool (error result or protocol error)?
- Does `pip check` pass next to the current pinned packages?
- Which hosts already speak 2026-07-28, and does the legacy-client path matter?
- Is Node 22.19 or newer available in WSL for the Inspector?

## Status
- 2.1.1 Study done: spec and SDK documentation read, notes written.
- Next: 2.1.2 Lab (install in a throwaway environment, inspect a reference server).
