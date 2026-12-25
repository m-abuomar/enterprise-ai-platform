import pytest

from eai.scripts.vector_db import reset_vector_db


class FakeAdapter:
    def __init__(self, name, log):
        self.name = name
        self.log = log

    def connect(self):
        self.log.append((self.name, "connect"))

    def reset(self):
        self.log.append((self.name, "reset"))


@pytest.fixture
def fakes(monkeypatch):
    """Replace the registry lookups with fakes that record what gets reset."""
    log = []
    asked = {"single": [], "all": 0}

    def get_adapter(name, embedder):
        asked["single"].append((name, embedder))
        return FakeAdapter(name, log)

    def get_all_adapters(embedder):
        asked["all"] += 1
        return [FakeAdapter(name, log) for name in ("chroma", "qdrant", "pgvector")]

    monkeypatch.setattr(
        reset_vector_db, "get_embedding_provider_from_config", lambda _config: "embedder"
    )
    monkeypatch.setattr(reset_vector_db, "get_adapter", get_adapter)
    monkeypatch.setattr(reset_vector_db, "get_all_adapters", get_all_adapters)
    return log, asked


def test_a_named_db_resets_only_that_adapter_connecting_first(fakes):
    log, asked = fakes

    reset_vector_db.reset("qdrant")

    assert log == [("qdrant", "connect"), ("qdrant", "reset")]
    assert asked == {"single": [("qdrant", "embedder")], "all": 0}


def test_all_resets_every_registered_adapter_in_order(fakes):
    log, asked = fakes

    reset_vector_db.reset("all")

    assert log == [
        ("chroma", "connect"),
        ("chroma", "reset"),
        ("qdrant", "connect"),
        ("qdrant", "reset"),
        ("pgvector", "connect"),
        ("pgvector", "reset"),
    ]
    assert asked == {"single": [], "all": 1}


def test_progress_is_printed_per_adapter(fakes, capsys):
    reset_vector_db.reset("chroma")

    out = capsys.readouterr().out
    assert "Resetting chroma..." in out
    assert "chroma reset complete." in out


def test_a_failing_reset_is_not_reported_as_complete(monkeypatch, capsys):
    class Broken(FakeAdapter):
        def reset(self):
            raise RuntimeError("db down")

    monkeypatch.setattr(reset_vector_db, "get_embedding_provider_from_config", lambda _config: None)
    monkeypatch.setattr(reset_vector_db, "get_adapter", lambda name, e: Broken(name, []))

    with pytest.raises(RuntimeError, match="db down"):
        reset_vector_db.reset("chroma")

    assert "reset complete" not in capsys.readouterr().out


def test_cli_passes_the_chosen_db_to_reset(monkeypatch):
    called = []
    monkeypatch.setattr(reset_vector_db, "reset", called.append)

    reset_vector_db.main(["--db", "pgvector"])

    assert called == ["pgvector"]


@pytest.mark.parametrize("argv", [[], ["--db", "mysql"], ["--db"]])
def test_cli_rejects_a_missing_or_unknown_db_and_resets_nothing(monkeypatch, capsys, argv):
    called = []
    monkeypatch.setattr(reset_vector_db, "reset", called.append)

    with pytest.raises(SystemExit) as excinfo:
        reset_vector_db.main(argv)

    assert excinfo.value.code == 2
    assert called == []


def test_the_cli_choices_are_the_three_dbs_plus_all():
    assert reset_vector_db.DB_CHOICES == ["chroma", "qdrant", "pgvector", "all"]
