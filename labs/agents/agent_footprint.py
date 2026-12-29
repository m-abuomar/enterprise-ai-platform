"""Memory and response time of the agent and of the plain RAG query (3.1.5).

One mode per process, so each has its own peak. Piped into a one-off container:
    docker compose run --rm -T app python - agent < labs/agents/agent_footprint.py
    docker compose run --rm -T app python - rag < labs/agents/agent_footprint.py
"""

import asyncio
import statistics
import sys
import time
from pathlib import Path

from eai.agents.common import AgentError, build_client
from eai.agents.search_agent import ask_agent, build_search
from eai.embeddings.base import get_embedding_provider_from_config
from eai.llm.base import get_llm_provider_from_config
from eai.rag.query import answer_question
from eai.settings import AppConfig
from eai.vector_db.base import get_adapter

QUESTION = "What Python version is used for local development?"
ASKS = 5


def read(path: str) -> str:
    try:
        return Path(path).read_text()
    except OSError:
        return ""


def mib_from_status(name: str) -> str:
    for line in read("/proc/self/status").splitlines():
        if line.startswith(name + ":"):
            return f"{int(line.split()[1]) / 1024:.0f} MiB"
    return "not read"


def mib_from_cgroup(name: str) -> str:
    value = read(f"/sys/fs/cgroup/{name}").strip()
    return f"{int(value) / 1024**2:.0f} MiB" if value.isdigit() else "not read"


def main(mode: str) -> None:
    start = time.perf_counter()
    config = AppConfig.load()
    # The agent leaves Ollama's model loaded between calls, so the plain query must as well.
    config.llm.keep_alive = "5m"
    embedder = get_embedding_provider_from_config(config)
    adapter = get_adapter(config.vector_db, embedder, max_results=config.retrieval.max_results)
    adapter.connect()
    if mode == "agent":
        search = build_search(adapter, config)

        def ask():
            # A new client for each run, as a client is bound to the event loop that used it.
            asyncio.run(
                ask_agent(
                    QUESTION,
                    build_client(config),
                    search,
                    config.llm.temperature,
                    max_tool_rounds=config.agent.max_tool_rounds,
                )
            )

    else:
        provider = get_llm_provider_from_config(config)

        def ask():
            answer_question(adapter, provider, QUESTION, config=config)

    model = (config.agent.model_name if mode == "agent" else None) or config.llm.model_name
    print(f"mode={mode} provider={config.llm.provider} model={model}")
    print(f"set-up: {time.perf_counter() - start:.1f} s")

    times = []
    for number in range(1, ASKS + 1):
        start = time.perf_counter()
        try:
            ask()
            outcome = "ok"
        except AgentError as error:
            outcome = f"AgentError: {error}"
        seconds = time.perf_counter() - start
        print(f"ask {number}: {seconds:.1f} s, {outcome}", flush=True)
        if outcome == "ok":
            times.append((number, seconds))

    later = [seconds for number, seconds in times if number > 1]
    if later:
        print(
            f"asks 2-{ASKS}, successful: {len(later)}, median {statistics.median(later):.1f} s, "
            f"range {min(later):.1f}-{max(later):.1f} s"
        )
    print(f"process peak resident: {mib_from_status('VmHWM')}")
    print(f"process swapped at end: {mib_from_status('VmSwap')}")
    print(f"container memory peak: {mib_from_cgroup('memory.peak')}")
    print(f"container swap peak: {mib_from_cgroup('memory.swap.peak')}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("agent", "rag"):
        sys.exit("Usage: python - agent|rag < labs/agents/agent_footprint.py")
    main(sys.argv[1])
