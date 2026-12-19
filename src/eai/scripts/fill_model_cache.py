"""Sub 2.5.7 - download the two Hugging Face models into the local cache (HF_HOME).

Loads the embedding model and the reranker the way the pipeline does, with the names from
AppConfig (config.yml), so no model name is written a second time. Needs internet and offline
mode off (HF_HUB_OFFLINE unset). The reranker is cached even when reranker.enabled is false,
because the offline checks (make mcp-server MCP_OFFLINE=true, make vm-env VM_ACTION=offline-on)
want both folders. An embedding provider that does not use the Hugging Face cache has no
model to cache (its `uses_hf_cache` flag is False), so only the reranker is loaded then.

Usage:
    python -m eai.scripts.fill_model_cache

Run by `make hf-cache-fill` (app container) and `make deploy-cache-fill` (VM).
"""

import sys

from huggingface_hub import constants

import eai.registrations  # noqa: F401 - registers the embedding providers
from eai.embeddings.base import EMBEDDING_PROVIDERS, get_embedding_provider_from_config
from eai.retrieval.reranking import _load_cross_encoder
from eai.settings import AppConfig


def main() -> int:
    # Read here, not at import time, so a test can change it.
    if constants.HF_HUB_OFFLINE:
        print(
            "Error: Hugging Face offline mode is on (HF_HUB_OFFLINE), so nothing can be "
            "downloaded. Switch it off and run again.",
            file=sys.stderr,
        )
        return 1
    config = AppConfig.load()
    provider_name = config.embedding.provider
    provider_class = EMBEDDING_PROVIDERS.get(provider_name)
    if provider_class is None:
        print(
            f"Error: unknown embedding provider '{provider_name}'. "
            f"Available: {EMBEDDING_PROVIDERS.names()}",
            file=sys.stderr,
        )
        return 1
    embedder_loaded = provider_class.uses_hf_cache
    if embedder_loaded:
        provider = get_embedding_provider_from_config(config)
        print(f"embedding model cached: {provider.model_name}")
    reranker_name = config.reranker.model_name
    _load_cross_encoder(reranker_name)
    print(f"reranker cached: {reranker_name}")
    if embedder_loaded:
        print("both models cached")
    else:
        print(f"embedding provider is {provider_name}: no Hugging Face embedding model to cache")
    return 0


if __name__ == "__main__":
    sys.exit(main())
