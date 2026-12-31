"""The smoke checks, with fakes: no database, no model."""

from types import SimpleNamespace

import pytest

from eai.scripts import smoke_checks


def use_collection(monkeypatch, count, seen=None):
    def get_collection(name):
        if seen is not None:
            seen.append(name)
        return SimpleNamespace(count=lambda: count)

    monkeypatch.setattr(
        smoke_checks.chromadb,
        "HttpClient",
        lambda **kwargs: SimpleNamespace(get_collection=get_collection),
    )


def test_the_index_check_counts_the_production_collection(monkeypatch):
    seen = []
    monkeypatch.delenv("SMOKE_COLLECTION", raising=False)
    use_collection(monkeypatch, 12, seen)

    assert smoke_checks.check_index() == "collection capstone_docs: 12 chunks"
    assert seen == ["capstone_docs"]


def test_an_empty_collection_fails(monkeypatch):
    monkeypatch.setenv("SMOKE_COLLECTION", "other")
    use_collection(monkeypatch, 0)

    with pytest.raises(RuntimeError, match="collection other is empty"):
        smoke_checks.check_index()


@pytest.mark.parametrize("reply", ["OK", "  "])
def test_the_llm_check_asks_for_a_short_reply(monkeypatch, reply):
    llm = SimpleNamespace(max_tokens=512, generate=lambda prompt: reply)
    monkeypatch.setattr(smoke_checks, "get_llm_provider_from_config", lambda config: llm)

    if reply.strip():
        assert "'OK'" in smoke_checks.check_llm()
    else:
        with pytest.raises(RuntimeError, match="empty reply"):
            smoke_checks.check_llm()
    assert llm.max_tokens == 16


def test_the_model_names_can_be_overridden(monkeypatch):
    loaded = []
    monkeypatch.setenv("SMOKE_RERANKER", "some/reranker")
    monkeypatch.setenv("SMOKE_EMBEDDING", "some-embedder")
    monkeypatch.setattr(smoke_checks, "CrossEncoder", loaded.append)
    monkeypatch.setattr(
        smoke_checks,
        "get_embedding_provider",
        lambda name, model_name: SimpleNamespace(model_name=model_name, dimension=3),
    )

    assert smoke_checks.check_reranker() == "reranker model loads: some/reranker"
    assert "model=some-embedder dim=3" in smoke_checks.check_embedding()
    assert loaded == ["some/reranker"]


def test_every_check_runs_and_one_failure_gives_exit_code_1(monkeypatch, capsys):
    def broken():
        raise ValueError("no\nmodel")

    monkeypatch.setattr(smoke_checks, "CHECKS", {"llm": broken, "agents": lambda: "built"})

    assert smoke_checks.main() == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("FAIL llm: ValueError: no")
    assert out[1] == "ok   built"


def test_all_passing_gives_exit_code_0(monkeypatch):
    monkeypatch.setattr(smoke_checks, "CHECKS", {"agents": lambda: "built"})

    assert smoke_checks.main() == 0
