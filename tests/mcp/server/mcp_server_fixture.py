"""Fixture collection for the MCP server tests that start the real server (Story 2.2.5).

Builds a small Chroma collection of its own, never the production one; the server is
pointed at it with EAI_MCP_COLLECTION. The MCP server test files that start the real server
share this corpus.
"""

import os
import sys

from mcp import StdioServerParameters

import eai.registrations  # noqa: F401 - registers embedders and adapters
from eai.chunking.base import Chunk, make_chunk_id
from eai.embeddings.base import get_embedding_provider_from_config
from eai.settings import AppConfig
from eai.vector_db.adapters.chroma import ChromaAdapter
from tests.support.paths import SRC

COLLECTION = "mcp_server_live_test"
QUESTION = "Should I create a venv inside the Dev Container?"

# (source, doc_type, text). The meta chunk is the nearest in meaning to the question on
# purpose, so the doc_type filter has something to exclude.
CORPUS = [
    (
        "dev-environment.md",
        "primary",
        "Do not create a venv inside the Dev Container. It is redundant, because the "
        "container already isolates the Python environment.",
    ),
    (
        "ml-fundamentals.md",
        "primary",
        "Supervised learning trains a model on labeled data, while unsupervised learning "
        "finds structure without labels.",
    ),
    (
        "cooking.md",
        "primary",
        "Simmer the tomato sauce for twenty minutes, stirring now and then, before adding "
        "the basil.",
    ),
    (
        "astronomy.md",
        "primary",
        "Jupiter is the largest planet in the solar system and has more than ninety known moons.",
    ),
    (
        "gardening.md",
        "primary",
        "Water tomato seedlings in the morning and keep the soil evenly moist but not soaked.",
    ),
    (
        "process-overview.md",
        "meta",
        "Meta note: whether to create a venv inside the Dev Container was discussed at length "
        "in this process document.",
    ),
]


def build_fixture_collection():
    adapter = ChromaAdapter(
        get_embedding_provider_from_config(AppConfig.load()), collection_name=COLLECTION
    )
    adapter.connect()
    adapter.reset()
    chunks = [
        Chunk(
            id=make_chunk_id(source, text),
            text=text,
            source_id=source,
            chunk_index=0,
            metadata={"doc_type": doc_type},
        )
        for source, doc_type, text in CORPUS
    ]
    adapter.upsert(chunks)
    assert adapter.count() == len(CORPUS)


DEV_CHUNK_ID = make_chunk_id("dev-environment.md", CORPUS[0][2])


def fixture_server_params(ollama_host=None):
    """The real server over stdio on the fixture collection, as a child of this process.

    The child gets this process's environment plus PYTHONPATH and EAI_MCP_COLLECTION.
    ollama_host sets OLLAMA_HOST for the child; None leaves whatever the environment has.
    """
    env = {**os.environ, "PYTHONPATH": str(SRC), "EAI_MCP_COLLECTION": COLLECTION}
    if ollama_host is not None:
        env["OLLAMA_HOST"] = ollama_host
    return StdioServerParameters(command=sys.executable, args=["-m", "eai.mcp.server"], env=env)
