"""Setup failures of the four ask commands are one error line, not a traceback."""

import pytest

from eai.scripts.agents import agent_ask, multi_agent_ask
from eai.scripts.rag import rag_eval, rag_query
from eai.scripts.setup_errors import SetupError, setup_step
from eai.settings import AppConfig
from eai.vector_db import connect
from eai.vector_db.connect import VectorDBConnectionError


def fail(*args, **kwargs):
    raise OSError("model\n  not found")


def test_a_failed_step_is_named_on_one_line_and_keeps_the_cause():
    with pytest.raises(SetupError) as excinfo, setup_step("set up the search"):
        fail()

    assert str(excinfo.value) == "could not set up the search (OSError: model not found)"
    assert isinstance(excinfo.value.__cause__, OSError)


def test_a_connection_error_passes_through():
    with pytest.raises(VectorDBConnectionError), setup_step("set up the search"):
        raise VectorDBConnectionError("could not connect")


ASK_COMMANDS = [agent_ask, multi_agent_ask, rag_query]


@pytest.mark.parametrize("command", ASK_COMMANDS)
def test_a_bad_configuration_is_one_error_line(monkeypatch, command):
    monkeypatch.setattr(command.AppConfig, "load", fail)

    with pytest.raises(SystemExit) as excinfo:
        command.main(["--question", "q"])

    assert excinfo.value.code == (
        "Error: could not load the configuration (OSError: model not found)"
    )


@pytest.mark.parametrize("command", ASK_COMMANDS)
def test_a_failed_embedding_setup_is_one_error_line(monkeypatch, command):
    monkeypatch.setattr(command.AppConfig, "load", lambda: AppConfig())
    monkeypatch.setattr(connect, "get_embedding_provider_from_config", fail)

    with pytest.raises(SystemExit) as excinfo:
        command.main(["--question", "q"])

    assert excinfo.value.code == "Error: could not set up the search (OSError: model not found)"


def test_rag_eval_reports_a_bad_configuration(monkeypatch, capsys):
    monkeypatch.setattr(rag_eval.AppConfig, "load", fail)

    assert rag_eval.main(["--no-output"]) == 2
    assert capsys.readouterr().err == (
        "error: could not load the configuration (OSError: model not found)\n"
    )


def test_rag_eval_reports_a_failed_embedding_setup(monkeypatch, capsys):
    monkeypatch.setattr(connect, "get_embedding_provider_from_config", fail)

    assert rag_eval.main(["--no-output"], config=AppConfig()) == 2
    assert capsys.readouterr().err == (
        "error: could not set up the search (OSError: model not found)\n"
    )
