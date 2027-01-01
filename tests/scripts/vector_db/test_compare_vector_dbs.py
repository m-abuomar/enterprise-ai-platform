"""Tests for src/eai/scripts/vector_db/compare_vector_dbs.py. No model or database is used."""

import json
from types import SimpleNamespace

import pytest

from eai.scripts.vector_db import compare_vector_dbs as compare
from eai.settings import AppConfig

EMBEDDER = SimpleNamespace(name="fake-embedder", dimension=3)


class FakeAdapter:
    def __init__(self, name, error=None):
        self.name = name
        self.error = error
        self.calls = []

    def connect(self):
        if self.error:
            raise RuntimeError(self.error)
        self.calls.append("connect")

    def reset(self):
        self.calls.append("reset")

    def upsert(self, chunks):
        self.calls.append(("upsert", chunks))

    def query(self, query_text, k):
        self.calls.append(("query", query_text, k))
        return {
            "documents": [["x" * 300]],
            "metadatas": [[{"source": "a.md"}]],
            "distances": [[0.25]],
        }


@pytest.fixture
def adapters(monkeypatch):
    strategy = SimpleNamespace(name="recursive", chunk_documents=lambda documents: ["chunk"])
    fakes = [FakeAdapter("broken", error="no server"), FakeAdapter("working")]
    monkeypatch.setattr(compare, "load_documents", lambda notes_dir: (["document"], None))
    monkeypatch.setattr(compare, "get_chunking_strategy_from_config", lambda config: strategy)
    monkeypatch.setattr(compare, "get_embedding_provider_from_config", lambda config: EMBEDDER)
    monkeypatch.setattr(compare, "get_all_adapters", lambda embedder: fakes)
    return fakes


def test_a_failing_adapter_does_not_stop_the_others(adapters):
    results = compare.run_comparison(query_text="question", config=AppConfig())

    assert results["broken"] == {"status": "error", "error": "no server"}
    assert results["working"]["status"] == "ok"
    assert results["working"]["top_results"] == [
        {"text": "x" * 200, "source": "a.md", "distance": 0.25}
    ]
    assert adapters[1].calls == [
        "connect",
        "reset",
        ("upsert", ["chunk"]),
        ("query", "question", compare.TOP_K),
    ]
    assert results["_meta"] == {
        "chunking_strategy": "recursive",
        "embedding_provider": "fake-embedder",
        "embedding_dimension": 3,
    }


def test_no_documents_is_an_error(adapters, monkeypatch):
    nothing = SimpleNamespace(summary=lambda: "0 loaded")
    monkeypatch.setattr(compare, "load_documents", lambda notes_dir: ([], nothing))

    with pytest.raises(AssertionError, match="No documents loaded from somewhere"):
        compare.run_comparison(dataset_dir="somewhere", config=AppConfig())


def test_results_are_saved_as_json_and_reported(adapters, tmp_path, capsys):
    results = compare.run_comparison(config=AppConfig())
    path = tmp_path / "results.json"

    compare.save_results(results, path)
    compare.print_report(results)

    assert json.loads(path.read_text()) == results
    output = capsys.readouterr().out
    assert "Provider: fake-embedder (dim=3)" in output
    assert "FAILED: no server" in output
    assert "(distance=0.2500, source=a.md)" in output
