"""The answer paths of eai.evaluation.pipelines, with fake agents and a fake retrieval."""

from contextlib import asynccontextmanager

import pytest

from eai.agents import common, multi_agent, retrieval, search_agent
from eai.chunking.chunk import Chunk
from eai.evaluation import pipelines
from eai.scripts.rag import rag_eval
from eai.settings import AppConfig


def chunk(text: str) -> Chunk:
    return Chunk(id=text, text=text, source_id=f"{text}.md", chunk_index=0)


@pytest.fixture
def agents(monkeypatch):
    """Both agents run two searches that share a passage; records the run's settings."""
    seen = {}
    passages = {"first": [chunk("a"), chunk("b")], "second": [chunk("b"), chunk("c")]}

    def build_retrieve(adapter, config):
        seen["top_k"] = config.retrieval.top_k

        async def retrieve(query):
            return passages[query]

        return retrieve

    async def graph(question, client, retrieve, prompt, temperature, **kwargs):
        await retrieve("first")
        await retrieve("second")
        return "from the graph"

    async def agent(question, client, search, temperature, **kwargs):
        await search("first")
        await search("second")
        return "from the agent"

    monkeypatch.setattr(common, "build_client", lambda config: None)
    monkeypatch.setattr(common, "build_retrieve", build_retrieve)
    monkeypatch.setattr(multi_agent, "ask_multi_agent", graph)
    monkeypatch.setattr(search_agent, "ask_agent", agent)
    return seen


@pytest.mark.parametrize("name", ["agent", "graph"])
def test_an_agent_returns_its_answer_and_each_passage_once(agents, name):
    config = AppConfig.model_validate({"retrieval": {"top_k": 2}})

    answer = pipelines.PIPELINES[name](None, config)(config)

    assert answer("q") == {
        "answer": f"from the {name}",
        "sources": ["a.md", "b.md", "c.md"],
        "contexts": ["a", "b", "c"],
    }
    assert agents["top_k"] == 2
    # Nothing is carried over to the next question.
    assert answer("q")["contexts"] == ["a", "b", "c"]


@pytest.mark.parametrize("name", ["agent", "graph"])
def test_a_model_that_cannot_be_built_fails_at_set_up(monkeypatch, name):
    def refuse(config):
        raise common.AgentError("no client")

    monkeypatch.setattr(common, "build_client", refuse)

    with pytest.raises(common.AgentError, match="no client"):
        pipelines.PIPELINES[name](None, AppConfig())


@pytest.mark.parametrize("pipeline", ["plain", "agent", "graph"])
def test_the_pipeline_flag_reaches_the_connection(monkeypatch, pipeline):
    seen = {}

    def connect(config, pipeline):
        seen["pipeline"] = pipeline
        raise rag_eval.EvaluationError("stop here")

    monkeypatch.setattr(rag_eval, "connect", connect)

    assert rag_eval.main(["--pipeline", pipeline, "--no-output"], config=AppConfig()) == 2
    assert seen["pipeline"] == pipeline


def test_an_unknown_pipeline_is_rejected():
    with pytest.raises(SystemExit):
        rag_eval.build_parser().parse_args(["--pipeline", "other"])


def test_the_graph_takes_its_passages_from_the_configured_retrieval(agents, monkeypatch):
    opened = []

    @asynccontextmanager
    async def open_retrieve(config, adapter):
        opened.append(config.agent.retrieval)

        async def through_server(query):
            return [chunk(f"served {query}")]

        yield through_server

    monkeypatch.setattr(retrieval, "open_retrieve", open_retrieve)
    config = AppConfig.model_validate({"agent": {"retrieval": "mcp"}})

    answer = pipelines.PIPELINES["graph"](None, config)(config)

    assert answer("q")["contexts"] == ["served first", "served second"]
    assert opened == ["mcp"]
