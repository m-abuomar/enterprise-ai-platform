"""The time limit and the one-at-a-time guard on ask (Story 2.6.3, eai.mcp.server.ask_limit).

No server, no Chroma, no model: a fake pipeline blocks on a threading.Event, so "the work is
still running" is something the test controls. 2.6.2 measured that an abandoned ask runs on to
the model call, and that a worker thread is not stopped by a disconnect. AskLimiter answers the
client at the time limit or at a disconnect, and refuses a second ask until the first one's
thread has really ended. Messages are literals on purpose, so a change fails loudly.
"""

import asyncio
import threading
import time
from types import SimpleNamespace

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from eai.mcp.server.ask_limit import AskLimiter
from eai.settings import AppConfig

RESULT = {"answer": "42", "sources": ["a.md"], "contexts": ["first"]}


class FakeAdapter:
    def count(self):
        return 5


class BlockingPipeline:
    """answer_question waits until `release` is set (or 10 s), then answers or raises."""

    def __init__(self, released=False, error=None):
        self.started = threading.Event()
        self.release = threading.Event()
        if released:
            self.release.set()
        self.calls = 0
        self._error = error

    def answer_question(self, adapter, llm, question, k=None, doc_type=None, config=None):
        self.calls += 1
        self.started.set()
        self.release.wait(timeout=10)
        if self._error:
            raise self._error
        return RESULT


def make_context(pipeline):
    return SimpleNamespace(
        adapter=FakeAdapter(),
        config=AppConfig.model_validate({"retrieval": {"top_k": 5}}),
        llm=object(),
        pipeline=pipeline,
    )


def wait_until(condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def test_a_finished_ask_returns_the_result_and_frees_the_guard():
    limiter = AskLimiter(time_limit=30)

    result = asyncio.run(
        limiter.run(make_context(BlockingPipeline(released=True)), "why?", None, None)
    )

    assert result == RESULT
    assert limiter.busy is False


def test_a_failing_ask_is_a_tool_error_and_frees_the_guard():
    limiter = AskLimiter(time_limit=30)
    pipeline = BlockingPipeline(released=True, error=RuntimeError("model down"))

    with pytest.raises(ToolError, match="RuntimeError: model down"):
        asyncio.run(limiter.run(make_context(pipeline), "why?", None, None))

    assert limiter.busy is False


def test_the_time_limit_gives_a_tool_error_while_the_work_goes_on():
    pipeline = BlockingPipeline()
    limiter = AskLimiter(time_limit=0.2)

    async def scenario():
        began = time.monotonic()
        with pytest.raises(ToolError, match="took longer than 0.2 s"):
            await limiter.run(make_context(pipeline), "why?", None, None)
        elapsed = time.monotonic() - began
        still_busy = limiter.busy
        pipeline.release.set()
        freed = await asyncio.to_thread(wait_until, lambda: not limiter.busy)
        return elapsed, still_busy, freed

    elapsed, still_busy, freed = asyncio.run(scenario())

    assert elapsed < 2
    assert pipeline.started.is_set()
    assert still_busy is True  # the thread was not stopped, so the guard still says busy
    assert freed is True  # and it clears when the thread ends


def test_a_cancelled_call_returns_at_once_and_the_guard_stays_busy():
    pipeline = BlockingPipeline()
    limiter = AskLimiter(time_limit=30)

    async def scenario():
        task = asyncio.create_task(limiter.run(make_context(pipeline), "why?", None, None))
        await asyncio.to_thread(pipeline.started.wait, 5)
        began = time.monotonic()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        elapsed = time.monotonic() - began
        still_busy = limiter.busy
        pipeline.release.set()
        freed = await asyncio.to_thread(wait_until, lambda: not limiter.busy)
        return elapsed, still_busy, freed

    elapsed, still_busy, freed = asyncio.run(scenario())

    assert elapsed < 2
    assert still_busy is True
    assert freed is True


def test_a_second_ask_is_refused_while_one_is_running_and_works_after_it_ends():
    first_pipeline = BlockingPipeline()
    second_pipeline = BlockingPipeline(released=True)
    third_pipeline = BlockingPipeline(released=True)
    limiter = AskLimiter(time_limit=30)

    async def scenario():
        first = asyncio.create_task(limiter.run(make_context(first_pipeline), "one", None, None))
        await asyncio.to_thread(first_pipeline.started.wait, 5)
        with pytest.raises(ToolError, match="an ask is still running"):
            await limiter.run(make_context(second_pipeline), "two", None, None)
        first_pipeline.release.set()
        first_result = await first
        freed = await asyncio.to_thread(wait_until, lambda: not limiter.busy)
        third_result = await limiter.run(make_context(third_pipeline), "three", None, None)
        return first_result, freed, third_result

    first_result, freed, third_result = asyncio.run(scenario())

    assert first_result == RESULT
    assert freed is True
    assert third_result == RESULT
    assert second_pipeline.calls == 0  # the refused ask never reached the pipeline
    assert third_pipeline.calls == 1
