import json

import pytest

from eai.evaluation.results import RESULTS_DIR
from eai.scripts.rag.rag_eval import DEFAULT_KEEP_ALIVE, build_parser, main
from eai.settings import AppConfig

GOLDEN_YAML = """
version: 1
cases:
  - id: oci
    question: Which shape?
    expected_source: a.md
    chunk_markers: [alpha]
    expected_keyphrases: [alpha]
  - id: other
    question: Something else?
    expected_source: a.md
    chunk_markers: [alpha]
    expected_keyphrases: [alpha]
"""
GOOD = {"answer": "It is alpha.", "sources": ["a.md"], "contexts": ["alpha text"]}
BAD = {"answer": "No idea.", "sources": ["a.md"], "contexts": ["alpha text"]}


class FakeAdapter:
    def __init__(self, documents=("chunk",)):
        self.documents = list(documents)

    def query(self, question, k=5, doc_type="primary"):
        return {"documents": [self.documents], "metadatas": [[{} for _ in self.documents]]}


def make_config(tmp_path, **extra):
    dataset = tmp_path / "golden.yaml"
    dataset.write_text(GOLDEN_YAML)
    return AppConfig.model_validate({"evaluation": {"dataset": str(dataset)}, **extra})


def make_connect(answer_for_config, adapter=None, seen=None):
    def connect_fn(config):
        if seen is not None:
            seen.append(config)
        return adapter or FakeAdapter(), answer_for_config

    return connect_fn


def reranker_decides(run_config):
    """Pipeline stand-in: only the reranker makes the 'oci' question come out right."""

    def answer(question):
        if question == "Which shape?" and not run_config.reranker.enabled:
            return BAD
        return GOOD

    return answer


def always(value):
    return lambda run_config: lambda question: value


# --- parser ---------------------------------------------------------------------------------


def test_parser_defaults_leave_everything_to_config():
    args = build_parser().parse_args([])

    assert args.modes is None
    assert args.rerank is None
    assert args.compare is False
    assert args.repeats is None
    assert args.keep_alive == DEFAULT_KEEP_ALIVE
    assert args.strict is False


def test_depth_flags_default_to_config():
    args = build_parser().parse_args([])

    assert args.top_k is None
    assert args.candidate_depth is None


@pytest.mark.parametrize("flag", ["--top-k", "--candidate-depth"])
def test_depth_flags_must_be_positive(flag):
    with pytest.raises(SystemExit):
        build_parser().parse_args([flag, "0"])


def test_depth_flags_reach_the_run_config(tmp_path):
    seen = []

    code = main(
        ["--top-k", "3", "--candidate-depth", "12", "--no-output"],
        connect_fn=make_connect(always(GOOD), seen=seen),
        config=make_config(tmp_path),
    )

    assert code == 0
    assert (seen[0].retrieval.top_k, seen[0].hybrid_search.candidate_depth) == (3, 12)


@pytest.mark.parametrize(("raw", "expected"), [("0", 0), ("10m", "10m"), ("300", 300)])
def test_keep_alive_is_an_int_when_numeric_else_a_string(raw, expected):
    assert build_parser().parse_args(["--keep-alive", raw]).keep_alive == expected


def test_mode_can_be_repeated_and_must_be_a_known_mode():
    assert build_parser().parse_args(["--mode", "vector", "--mode", "hybrid"]).modes == [
        "vector",
        "hybrid",
    ]
    with pytest.raises(SystemExit):
        build_parser().parse_args(["--mode", "fuzzy"])


def test_repeats_and_k_must_be_positive():
    for flag in ("--repeats", "--k"):
        with pytest.raises(SystemExit):
            build_parser().parse_args([flag, "0"])


def test_conflicting_flags_are_rejected(tmp_path):
    config = make_config(tmp_path)
    for argv in (["--compare", "--mode", "vector"], ["--compare", "--rerank", "on"]):
        with pytest.raises(SystemExit):
            main(argv, connect_fn=make_connect(always(GOOD)), config=config)
    with pytest.raises(SystemExit):
        main(["--output", "x.json", "--no-output"], config=config)


# --- main -----------------------------------------------------------------------------------


def test_default_run_uses_config_and_writes_a_result_file(tmp_path, capsys):
    config = make_config(tmp_path, reranker={"enabled": True})
    out = tmp_path / "result.json"

    code = main(["--output", str(out)], connect_fn=make_connect(reranker_decides), config=config)

    assert code == 0
    text = capsys.readouterr().out
    assert "vector/rerank" in text and "2 cases" in text
    payload = json.loads(out.read_text())
    assert [r["combination"]["label"] for r in payload["runs"]] == ["vector/rerank"]
    assert payload["repeats"] == 1


def test_the_result_file_records_the_pipeline(tmp_path):
    output = tmp_path / "result.json"

    main(
        ["--pipeline", "graph", "--output", str(output)],
        connect_fn=make_connect(always(GOOD)),
        config=make_config(tmp_path),
    )

    assert json.loads(output.read_text())["pipeline"] == "graph"


def test_compare_shows_the_reranker_difference_and_the_skip(tmp_path, capsys):
    config = make_config(tmp_path)

    code = main(
        ["--compare", "--no-output"], connect_fn=make_connect(reranker_decides), config=config
    )

    out = capsys.readouterr().out
    assert code == 0  # failures are information in a comparison, not an error
    assert "skipped all/no-rerank: mode=all requires the reranker" in out
    oci_row = next(line for line in out.splitlines() if line.startswith("oci"))
    assert "FAIL" in oci_row and "ok" in oci_row


def test_strict_turns_a_failed_case_into_exit_1(tmp_path):
    config = make_config(tmp_path)
    argv = ["--rerank", "off", "--no-output"]

    assert main(argv, connect_fn=make_connect(reranker_decides), config=config) == 0
    assert main([*argv, "--strict"], connect_fn=make_connect(reranker_decides), config=config) == 1


def test_a_pipeline_error_always_exits_1(tmp_path):
    def boom(run_config):
        def answer(question):
            raise RuntimeError("ollama down")

        return answer

    code = main(["--no-output"], connect_fn=make_connect(boom), config=make_config(tmp_path))

    assert code == 1


def test_an_empty_index_stops_before_any_generation(tmp_path, capsys):
    calls = []

    def answer_for(run_config):
        def answer(question):
            calls.append(question)
            return GOOD

        return answer

    connect_fn = make_connect(answer_for, adapter=FakeAdapter(documents=[]))

    code = main(["--no-output"], connect_fn=connect_fn, config=make_config(tmp_path))

    assert code == 2
    assert calls == []
    assert "make rag-demo" in capsys.readouterr().err


def test_an_unreachable_vector_db_is_a_clear_error_not_a_traceback(tmp_path, monkeypatch, capsys):
    class DownAdapter:
        def connect(self):
            raise ValueError("Could not connect to a Chroma server.\nAre you sure it is running?")

    monkeypatch.setattr(
        "eai.vector_db.connect.get_embedding_provider_from_config",
        lambda config: object(),
    )
    monkeypatch.setattr(
        "eai.vector_db.connect.get_adapter_from_config", lambda config, embedder: DownAdapter()
    )
    config = make_config(tmp_path)

    code = main(["--no-output"], config=config)

    err = capsys.readouterr().err
    assert code == 2
    assert config.vector_db in err
    assert "make up" in err
    assert "Traceback" not in err
    assert "server. Are you sure" in err


def test_repeats_run_each_combination_that_many_times(tmp_path):
    asked = []

    def answer_for(run_config):
        def answer(question):
            asked.append(question)
            return GOOD

        return answer

    main(
        ["--repeats", "3", "--no-output"],
        connect_fn=make_connect(answer_for),
        config=make_config(tmp_path),
    )

    assert len(asked) == 3 * 2


def test_keep_alive_override_reaches_the_connection_and_is_recorded(tmp_path):
    seen = []
    out = tmp_path / "r.json"

    main(
        ["--output", str(out)],
        connect_fn=make_connect(always(GOOD), seen=seen),
        config=make_config(tmp_path),
    )

    assert seen[0].llm.keep_alive == DEFAULT_KEEP_ALIVE
    assert json.loads(out.read_text())["config"]["llm"]["keep_alive"] == DEFAULT_KEEP_ALIVE


def test_unsupported_combination_is_a_clear_error_before_connecting(tmp_path, capsys):
    connected = []
    config = make_config(tmp_path, vector_db="qdrant")

    code = main(
        ["--mode", "hybrid"],
        connect_fn=lambda cfg: connected.append(cfg) or (FakeAdapter(), always(GOOD)),
        config=config,
    )

    assert code == 2
    assert connected == []
    assert "Chroma" in capsys.readouterr().err


def test_default_output_goes_to_the_results_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("eai.evaluation.results.RESULTS_DIR", tmp_path / "results")

    main(
        ["--tag", "t"],
        connect_fn=make_connect(always(GOOD)),
        config=make_config(tmp_path),
    )

    written = list((tmp_path / "results").glob("*-t.json"))
    assert len(written) == 1
    assert RESULTS_DIR.name == "results"


# --- retrieval through MCP ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("flags", "agent"),
    [(["--retrieval", "mcp"], {}), ([], {"retrieval": "mcp"})],
    ids=["flag", "config"],
)
def test_mcp_retrieval_is_labelled_and_recorded_as_vector_search(tmp_path, flags, agent):
    out = tmp_path / "results.json"
    seen = []

    code = main(
        ["--pipeline", "graph", "--output", str(out), *flags],
        connect_fn=make_connect(always(GOOD), seen=seen),
        config=make_config(tmp_path, agent=agent),
    )

    payload = json.loads(out.read_text())
    assert code == 0
    assert seen[0].agent.retrieval == "mcp"
    assert payload["config"]["agent"]["retrieval"] == "mcp"
    assert payload["runs"][0]["combination"]["label"] == "vector/no-rerank"


def test_the_retrieval_flag_overrides_the_config(tmp_path):
    seen = []

    main(
        ["--pipeline", "graph", "--retrieval", "direct", "--rerank", "on", "--no-output"],
        connect_fn=make_connect(always(GOOD), seen=seen),
        config=make_config(tmp_path, agent={"retrieval": "mcp"}),
    )

    assert seen[0].agent.retrieval == "direct"


@pytest.mark.parametrize("pipeline", ["plain", "agent"])
def test_mcp_retrieval_needs_the_graph(tmp_path, pipeline):
    with pytest.raises(SystemExit):
        main(
            ["--pipeline", pipeline, "--retrieval", "mcp", "--no-output"],
            connect_fn=make_connect(always(GOOD)),
            config=make_config(tmp_path),
        )


@pytest.mark.parametrize(
    "flags",
    [["--compare"], ["--mode", "hybrid"]],
)
def test_mcp_retrieval_rejects_settings_the_server_does_not_have(tmp_path, capsys, flags):
    seen = []

    code = main(
        ["--pipeline", "graph", "--retrieval", "mcp", "--no-output", *flags],
        connect_fn=make_connect(always(GOOD), seen=seen),
        config=make_config(tmp_path),
    )

    assert code == 2
    assert not seen
    assert "is vector search" in capsys.readouterr().err


def test_mcp_retrieval_runs_with_the_reranker_off_and_on(tmp_path):
    out = tmp_path / "results.json"

    code = main(
        ["--pipeline", "graph", "--retrieval", "mcp", "--rerank", "both", "--output", str(out)],
        connect_fn=make_connect(always(GOOD)),
        config=make_config(tmp_path),
    )

    labels = [run["combination"]["label"] for run in json.loads(out.read_text())["runs"]]
    assert code == 0
    assert labels == ["vector/no-rerank", "vector/rerank"]


def test_the_other_pipelines_ignore_agent_retrieval_in_the_config(tmp_path):
    out = tmp_path / "results.json"

    main(
        ["--rerank", "on", "--output", str(out)],
        connect_fn=make_connect(always(GOOD)),
        config=make_config(tmp_path, agent={"retrieval": "mcp"}),
    )

    assert json.loads(out.read_text())["runs"][0]["combination"]["label"] == "vector/rerank"
