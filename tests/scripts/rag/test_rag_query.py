import pytest

from eai.loaders.doc_type import DOC_TYPES
from eai.scripts.rag import rag_query
from eai.settings import AppConfig, RetrievalMode
from eai.vector_db import connect


class FakeAdapter:
    def __init__(self):
        self.connected = False

    def connect(self):
        self.connected = True


@pytest.fixture
def pipeline(monkeypatch):
    """Fake every service rag_query builds and record what answer_question receives."""
    seen = {"calls": [], "adapter": FakeAdapter(), "built_with": []}

    def get_adapter_from_config(config, embedder):
        seen["built_with"].append(config.vector_db)
        seen["max_results"] = config.retrieval.max_results
        return seen["adapter"]

    def answer_question(adapter, llm, question, **kwargs):
        seen["calls"].append({"adapter": adapter, "question": question, **kwargs})
        seen["connected_at_call"] = adapter.connected
        return {"answer": "The answer.", "sources": ["a.md", "b.md", "a.md"], "contexts": []}

    monkeypatch.setattr(connect, "get_embedding_provider_from_config", lambda config: "embedder")
    monkeypatch.setattr(connect, "get_adapter_from_config", get_adapter_from_config)
    monkeypatch.setattr(rag_query, "get_llm_provider_from_config", lambda config: "llm")
    monkeypatch.setattr(rag_query, "answer_question", answer_question)
    return seen


BASE = AppConfig.model_validate(
    {"retrieval": {"mode": "vector", "top_k": 5}, "reranker": {"enabled": True}}
)


def test_without_overrides_the_config_is_used_as_loaded(pipeline):
    rag_query.main(["--question", "q"], config=BASE)

    call = pipeline["calls"][0]
    assert call["config"] == BASE
    assert (call["k"], call["doc_type"], call["question"]) == (None, None, "q")


def test_mode_and_reranker_overrides_reach_the_pipeline_config(pipeline):
    rag_query.main(["--question", "q", "--mode", "hybrid", "--no-reranker"], config=BASE)

    config = pipeline["calls"][0]["config"]
    assert config.retrieval.mode.value == "hybrid"
    assert config.reranker.enabled is False
    assert config.retrieval.top_k == 5  # untouched
    assert BASE.retrieval.mode.value == "vector" and BASE.reranker.enabled is True


def test_reranker_can_be_forced_on(pipeline):
    off = BASE.model_validate({"reranker": {"enabled": False}})

    rag_query.main(["--question", "q", "--reranker"], config=off)

    assert pipeline["calls"][0]["config"].reranker.enabled is True


def test_k_and_doc_type_are_passed_through(pipeline):
    rag_query.main(["--question", "q", "--k", "3", "--doc-type", "meta"], config=BASE)

    call = pipeline["calls"][0]
    assert (call["k"], call["doc_type"]) == (3, "meta")


def test_the_adapter_is_connected_before_asking(pipeline):
    rag_query.main(["--question", "q"], config=BASE)

    assert pipeline["connected_at_call"] is True
    assert pipeline["built_with"] == ["chroma"]


def test_the_answer_is_printed_with_collapsed_sources(pipeline, capsys):
    rag_query.main(["--question", "q"], config=BASE)

    out = capsys.readouterr().out.splitlines()
    assert out[0] == "The answer."
    assert out[1] == "Sources: a.md (x2), b.md"


@pytest.mark.parametrize(
    "argv",
    [[], ["--question", "q", "--mode", "fuzzy"], ["--question", "q", "--doc-type", "other"]],
)
def test_bad_arguments_exit_before_any_service_is_built(pipeline, argv):
    with pytest.raises(SystemExit) as excinfo:
        rag_query.main(argv, config=BASE)

    assert excinfo.value.code == 2
    assert pipeline["built_with"] == [] and pipeline["calls"] == []


def test_the_configured_max_results_is_passed_to_the_adapter(pipeline):
    config = AppConfig.model_validate(
        {"retrieval": {"max_results": 7}, "hybrid_search": {"candidate_depth": 7}}
    )

    rag_query.main(["--question", "q"], config=config)

    assert pipeline["max_results"] == 7


@pytest.mark.parametrize("answer", ["", "[Source: a.md]"])
def test_unusable_answer_exits_with_an_error(pipeline, monkeypatch, capsys, answer):
    result = {"answer": answer, "sources": ["a.md"], "contexts": []}
    monkeypatch.setattr(rag_query, "answer_question", lambda *args, **kwargs: result)

    with pytest.raises(SystemExit, match="^Error: "):
        rag_query.main(["--question", "q"], config=BASE)

    assert capsys.readouterr().out == ""


def test_a_cloudflare_failure_is_one_error_line(pipeline, monkeypatch):
    def failing(*args, **kwargs):
        raise rag_query.CloudflareError("the answer was cut off")

    monkeypatch.setattr(rag_query, "answer_question", failing)

    with pytest.raises(SystemExit, match="^Error: the answer was cut off$"):
        rag_query.main(["--question", "q"], config=BASE)


def test_any_other_failure_of_the_query_is_one_error_line(pipeline, monkeypatch):
    def failing(*args, **kwargs):
        raise ConnectionError("Failed to connect\n  to Ollama")

    monkeypatch.setattr(rag_query, "answer_question", failing)

    with pytest.raises(SystemExit) as info:
        rag_query.main(["--question", "q"], config=BASE)

    assert info.value.code == (
        "Error: the query failed (ConnectionError: Failed to connect to Ollama)"
    )


def test_a_stopped_database_is_a_one_line_error(pipeline, monkeypatch):
    def refuse():
        raise ValueError("Could not\n connect")

    monkeypatch.setattr(pipeline["adapter"], "connect", refuse)

    with pytest.raises(SystemExit) as info:
        rag_query.main(["--question", "q"], config=BASE)

    assert str(info.value) == (
        "Error: could not connect to the chroma vector database (ValueError: Could not connect). "
        "Is the stack running? Start it with `make up`."
    )
    assert pipeline["calls"] == []


def test_the_choices_are_the_retrieval_modes_and_doc_types_of_the_platform():
    choices = {action.dest: action.choices for action in rag_query.build_parser()._actions}

    assert list(choices["mode"]) == [mode.value for mode in RetrievalMode]
    assert choices["doc_type"] == DOC_TYPES
