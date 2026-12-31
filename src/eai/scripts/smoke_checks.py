"""The smoke checks that run inside an app container: index, model, reranker, embedder, agents.

`make smoke` runs it locally and scripts/vm-smoke.sh runs it on the VM. One line per check,
"ok" or "FAIL", and exit code 1 when any failed. The model is asked for one short reply.
SMOKE_COLLECTION, SMOKE_RERANKER and SMOKE_EMBEDDING override the names, to show a check fails.
"""

import os
import sys
from collections.abc import Callable

import chromadb
from sentence_transformers import CrossEncoder

from eai.embeddings.base import get_embedding_provider, get_embedding_provider_from_config
from eai.llm.base import get_llm_provider_from_config
from eai.scripts.agents.check_agents import check_agents
from eai.settings import AppConfig, DeploymentSettings
from eai.text import one_line

DEFAULT_COLLECTION = "capstone_docs"


def check_index() -> str:
    name = os.environ.get("SMOKE_COLLECTION") or DEFAULT_COLLECTION
    settings = DeploymentSettings()
    client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
    count = client.get_collection(name).count()
    if not count:
        raise RuntimeError(f"collection {name} is empty")
    return f"collection {name}: {count} chunks"


def check_llm() -> str:
    config = AppConfig.load()
    llm = get_llm_provider_from_config(config)
    if hasattr(llm, "max_tokens"):
        llm.max_tokens = 16
    reply = llm.generate("Reply with the single word OK").strip()
    if not reply:
        raise RuntimeError("llm returned an empty reply")
    return f"llm {config.llm.provider} / {config.llm.model_name}: {reply[:40]!r}"


def check_reranker() -> str:
    model = os.environ.get("SMOKE_RERANKER") or AppConfig.load().reranker.model_name
    CrossEncoder(model)
    return f"reranker model loads: {model}"


def check_embedding() -> str:
    override = os.environ.get("SMOKE_EMBEDDING")
    if override:
        provider = get_embedding_provider("sentence_transformers", model_name=override)
    else:
        provider = get_embedding_provider_from_config(AppConfig.load())
    model = getattr(provider, "model_name", "?")
    kind = type(provider).__name__
    return f"embedding provider builds: {kind} model={model} dim={provider.dimension}"


def check_agent_code() -> str:
    return f"agents build: {check_agents(AppConfig.load())}"


CHECKS: dict[str, Callable[[], str]] = {
    "index": check_index,
    "llm": check_llm,
    "reranker model": check_reranker,
    "embedding model": check_embedding,
    "agents": check_agent_code,
}


def main() -> int:
    failed = 0
    for label, check in CHECKS.items():
        try:
            print(f"ok   {check()}", flush=True)
        except Exception as exc:
            failed += 1
            print(f"FAIL {label}: {type(exc).__name__}: {one_line(exc)[:160]}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
