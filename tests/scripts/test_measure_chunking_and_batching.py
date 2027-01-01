"""Tests for src/eai/scripts/measure_chunking_and_batching.py. No model or database is used."""

from types import SimpleNamespace

import pytest

from eai.repo_paths import NOTES_DIR
from eai.scripts import measure_chunking_and_batching as measure


class Loaded(Exception):
    """Stops the measurement once the folder is known."""


@pytest.mark.parametrize("run", [measure.compare_strategies, measure.measure_batching])
def test_notes_are_loaded_from_the_repo_not_the_current_folder(run, tmp_path, monkeypatch):
    def load_documents(source_dir):
        raise Loaded(source_dir)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(measure, "get_embedding_provider_from_config", lambda config: None)
    monkeypatch.setattr(measure, "load_documents", load_documents)

    with pytest.raises(Loaded) as excinfo:
        run()

    assert excinfo.value.args == (str(NOTES_DIR),)


@pytest.fixture
def fakes(monkeypatch):
    """Replaces the loader, strategies, embedder and Chroma adapter, and records the calls."""
    calls = []

    class Embedder:
        name = "fake-embedder"
        dimension = 3

        def embed(self, texts):
            calls.append(("embed", texts))

        def embed_one(self, text):
            calls.append(("embed_one", text))

    class Adapter:
        def __init__(self, embedder, collection_name):
            calls.append(("collection", collection_name))

        def connect(self):
            pass

        def reset(self):
            calls.append("reset")

        def upsert(self, chunks):
            calls.append(("upsert", len(chunks)))

        def query(self, query_text, k):
            return {
                "documents": [["top text"]],
                "distances": [[0.5]],
                "metadatas": [[{"source": "a.md"}]],
            }

    chunks = [SimpleNamespace(text="one"), SimpleNamespace(text="two")]
    result = SimpleNamespace(summary=lambda: "1 loaded")
    monkeypatch.setattr(measure, "get_embedding_provider_from_config", lambda config: Embedder())
    monkeypatch.setattr(measure, "load_documents", lambda source_dir: (["document"], result))
    monkeypatch.setattr(
        measure,
        "get_chunking_strategy",
        lambda name, **config: SimpleNamespace(chunk_documents=lambda documents: chunks),
    )
    monkeypatch.setattr(measure, "ChromaAdapter", Adapter)
    return calls


def test_each_strategy_is_indexed_in_its_own_collection(fakes, capsys):
    measure.compare_strategies()

    assert fakes == [
        ("collection", "strategy_compare_recursive"),
        "reset",
        ("upsert", 2),
        ("collection", "strategy_compare_token"),
        "reset",
        ("upsert", 2),
    ]
    assert "(dist=0.5000, source=a.md) 'top text'" in capsys.readouterr().out


def test_batching_embeds_all_texts_once_and_then_one_by_one(fakes, capsys):
    measure.measure_batching()

    assert fakes == [("embed", ["one", "two"]), ("embed_one", "one"), ("embed_one", "two")]
    assert "Speedup:" in capsys.readouterr().out
