"""Tests for src/eai/scripts/measure_chunking_and_batching.py. No model or database is used."""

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
