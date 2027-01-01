"""Sub 2.5.7 - download the two Hugging Face models into the local cache (HF_HOME).

Loads the embedding model and the reranker the way the pipeline does, with the names from
AppConfig (config.yml), so no model name is written a second time. Needs internet and offline
mode off (HF_HUB_OFFLINE unset). The reranker is cached even when reranker.enabled is false,
because the offline checks (make mcp-server MCP_OFFLINE=true, make vm-env VM_ACTION=offline-on)
want both folders. An embedding provider that does not use the Hugging Face cache has no
model to cache (its `uses_hf_cache` flag is False), so only the reranker is loaded then.

Usage:
    python -m eai.scripts.fill_model_cache            download and load both models
    python -m eai.scripts.fill_model_cache --check    only report missing cache folders

Run by `make hf-cache-fill` (app container) and `make deploy-cache-fill` (VM). --check is run by
`make mcp-server MCP_OFFLINE=true` and `scripts/vm-env.sh offline-on`. It loads no model and
prints nothing on success, so it is safe in front of a stdio server.
"""

import argparse
import sys
from pathlib import Path

from huggingface_hub import constants

from eai.embeddings.base import (
    DEFAULT_SENTENCE_TRANSFORMERS_MODEL,
    EMBEDDING_PROVIDERS,
    get_embedding_provider_from_config,
)
from eai.retrieval.reranking import load_cross_encoder
from eai.settings import AppConfig


def cache_folder(model_name: str) -> str:
    """The folder a model has under the hub cache."""
    # sentence-transformers adds its own organisation to a bare model name
    if "/" not in model_name:
        model_name = f"sentence-transformers/{model_name}"
    return "models--" + model_name.replace("/", "--")


def required_folders(config: AppConfig) -> list[str]:
    """The cache folders the configured models need. Does not load the provider plugins,
    which would import the model libraries."""
    models = []
    if config.embedding.provider == "sentence_transformers":
        models.append(config.embedding.model_name or DEFAULT_SENTENCE_TRANSFORMERS_MODEL)
    models.append(config.reranker.model_name)
    return [cache_folder(model) for model in models]


def check() -> int:
    hub = Path(constants.HF_HUB_CACHE)
    missing = [f for f in required_folders(AppConfig.load()) if not (hub / f).is_dir()]
    for folder in missing:
        print(f"Missing model cache: {folder}", file=sys.stderr)
    return 1 if missing else 0


def main(argv: tuple[str, ...] | list[str] = ()) -> int:
    parser = argparse.ArgumentParser(description="Fill or check the Hugging Face model cache.")
    parser.add_argument("--check", action="store_true", help="only report missing cache folders")
    if parser.parse_args(argv).check:
        return check()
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
    load_cross_encoder(reranker_name)
    print(f"reranker cached: {reranker_name}")
    if embedder_loaded:
        print("both models cached")
    else:
        print(f"embedding provider is {provider_name}: no Hugging Face embedding model to cache")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
