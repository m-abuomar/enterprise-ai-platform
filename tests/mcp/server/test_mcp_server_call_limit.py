"""The time limit, the queue and the running cap (Story 2.6.3, 2.6.7, mcp.server.call_limit).

No server, no Chroma, no model: a fake pipeline blocks on a threading.Event, so "the work is
still running" is something the test controls. 2.6.2 measured that an abandoned ask runs on to
the model call, and that a worker thread is not stopped by a disconnect. CallLimiter answers the
client at the time limit or at a disconnect, queues further calls in arrival order, and refuses
one when the queue is full. Messages are literals on purpose, so a change fails loudly.
"""

import asyncio
import inspect
import threading
import time
from types import SimpleNamespace

import pytest
from anyio import to_thread
from mcp.server.mcpserver.exceptions import ToolError

from eai.mcp.server import tools
from eai.mcp.server.call_limit import CallLimiter, Limits, limited_by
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


def ask_limiter(time_limit, max_waiting=3):
    return CallLimiter("ask", Limits(time_limit, max_running=1, max_waiting=max_waiting))


def wait_until(condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def test_a_finished_ask_returns_the_result_and_frees_the_guard():
    limiter = ask_limiter(30)

    result = asyncio.run(
        limiter.run(
            tools.run_ask, make_context(BlockingPipeline(released=True)), "why?", None, None
        )
    )

    assert result == RESULT
    assert limiter.running == 0


def test_a_failing_ask_is_a_tool_error_and_frees_the_guard():
    limiter = ask_limiter(30)
    pipeline = BlockingPipeline(released=True, error=RuntimeError("model down"))

    with pytest.raises(ToolError, match="RuntimeError: model down"):
        asyncio.run(limiter.run(tools.run_ask, make_context(pipeline), "why?", None, None))

    assert limiter.running == 0


def test_the_time_limit_gives_a_tool_error_while_the_work_goes_on():
    pipeline = BlockingPipeline()
    limiter = ask_limiter(0.2)

    async def scenario():
        began = time.monotonic()
        with pytest.raises(ToolError, match="took longer than 0.2 s"):
            await limiter.run(tools.run_ask, make_context(pipeline), "why?", None, None)
        elapsed = time.monotonic() - began
        still_busy = limiter.running == 1
        pipeline.release.set()
        freed = await asyncio.to_thread(wait_until, lambda: limiter.running == 0)
        return elapsed, still_busy, freed

    elapsed, still_busy, freed = asyncio.run(scenario())

    assert elapsed < 2
    assert pipeline.started.is_set()
    assert still_busy is True  # the thread was not stopped, so the guard still says busy
    assert freed is True  # and it clears when the thread ends


def test_a_cancelled_call_returns_at_once_and_the_guard_stays_busy():
    pipeline = BlockingPipeline()
    limiter = ask_limiter(30)

    async def scenario():
        task = asyncio.create_task(
            limiter.run(tools.run_ask, make_context(pipeline), "why?", None, None)
        )
        await asyncio.to_thread(pipeline.started.wait, 5)
        began = time.monotonic()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        elapsed = time.monotonic() - began
        still_busy = limiter.running == 1
        pipeline.release.set()
        freed = await asyncio.to_thread(wait_until, lambda: limiter.running == 0)
        return elapsed, still_busy, freed

    elapsed, still_busy, freed = asyncio.run(scenario())

    assert elapsed < 2
    assert still_busy is True
    assert freed is True


def start(limiter, pipeline, question):
    return asyncio.create_task(
        limiter.run(tools.run_ask, make_context(pipeline), question, None, None)
    )


def test_a_second_ask_waits_and_runs_after_the_first_has_ended():
    first_pipeline = BlockingPipeline()
    second_pipeline = BlockingPipeline(released=True)
    limiter = ask_limiter(30)

    async def scenario():
        first = start(limiter, first_pipeline, "one")
        await asyncio.to_thread(first_pipeline.started.wait, 5)
        second = start(limiter, second_pipeline, "two")
        await asyncio.sleep(0.2)
        calls_while_waiting = second_pipeline.calls
        first_pipeline.release.set()
        return calls_while_waiting, await first, await second

    calls_while_waiting, first_result, second_result = asyncio.run(scenario())

    assert calls_while_waiting == 0
    assert first_result == second_result == RESULT
    assert second_pipeline.calls == 1
    assert limiter.running == 0
    assert limiter.queue_length == 0


def test_an_ask_is_refused_when_the_queue_is_full():
    first_pipeline = BlockingPipeline()
    third_pipeline = BlockingPipeline(released=True)
    limiter = ask_limiter(30, max_waiting=1)

    async def scenario():
        first = start(limiter, first_pipeline, "one")
        await asyncio.to_thread(first_pipeline.started.wait, 5)
        second = start(limiter, BlockingPipeline(released=True), "two")
        await asyncio.sleep(0.2)
        with pytest.raises(ToolError, match="the ask queue is full"):
            await limiter.run(tools.run_ask, make_context(third_pipeline), "three", None, None)
        first_pipeline.release.set()
        await first
        await second

    asyncio.run(scenario())

    assert third_pipeline.calls == 0


def test_a_waiting_ask_gives_up_at_the_time_limit_without_starting():
    first_pipeline = BlockingPipeline()
    second_pipeline = BlockingPipeline(released=True)
    limiter = ask_limiter(0.3)

    async def scenario():
        first = start(limiter, first_pipeline, "one")
        await asyncio.to_thread(first_pipeline.started.wait, 5)
        with pytest.raises(ToolError, match="it did not start"):
            await limiter.run(tools.run_ask, make_context(second_pipeline), "two", None, None)
        with pytest.raises(ToolError, match="may still be running"):
            await first
        state = (limiter.running, limiter.queue_length)
        first_pipeline.release.set()
        await asyncio.to_thread(wait_until, lambda: limiter.running == 0)
        return state

    assert asyncio.run(scenario()) == (1, 0)
    assert second_pipeline.calls == 0


def test_a_cancelled_waiting_ask_leaves_the_waiting_place_free():
    first_pipeline = BlockingPipeline()
    limiter = ask_limiter(30)

    async def scenario():
        first = start(limiter, first_pipeline, "one")
        await asyncio.to_thread(first_pipeline.started.wait, 5)
        second = start(limiter, BlockingPipeline(released=True), "two")
        await asyncio.sleep(0.2)
        second.cancel()
        with pytest.raises(asyncio.CancelledError):
            await second
        state = (limiter.running, limiter.queue_length)
        first_pipeline.release.set()
        await first
        return state

    assert asyncio.run(scenario()) == (1, 0)


def test_an_ask_given_up_before_its_thread_started_does_not_leave_the_guard_busy():
    pipeline = BlockingPipeline(released=True)
    limiter = ask_limiter(0.2)
    hold = threading.Event()

    async def scenario():
        to_thread.current_default_thread_limiter().total_tokens = 1
        blocker = asyncio.create_task(to_thread.run_sync(hold.wait, 5))
        await asyncio.sleep(0.05)
        with pytest.raises(ToolError, match="took longer than"):
            await limiter.run(tools.run_ask, make_context(pipeline), "why?", None, None)
        running = limiter.running
        hold.set()
        await blocker
        return running

    assert asyncio.run(scenario()) == 0
    assert pipeline.calls == 0


class NamedPipeline(BlockingPipeline):
    """Records the order in which questions reach the pipeline."""

    def __init__(self, order):
        super().__init__(released=True)
        self.order = order

    def answer_question(self, adapter, llm, question, k=None, doc_type=None, config=None):
        self.order.append(question)
        return RESULT


def test_three_asks_wait_by_default_and_run_in_arrival_order():
    first_pipeline = BlockingPipeline()
    order = []
    limiter = ask_limiter(30)

    async def scenario():
        first = start(limiter, first_pipeline, "one")
        await asyncio.to_thread(first_pipeline.started.wait, 5)
        waiting = []
        for question in ["two", "three", "four"]:
            waiting.append(start(limiter, NamedPipeline(order), question))
            await asyncio.sleep(0.05)
        queued = limiter.queue_length
        with pytest.raises(ToolError, match="the ask queue is full"):
            await limiter.run(tools.run_ask, make_context(NamedPipeline(order)), "five", None, None)
        first_pipeline.release.set()
        await asyncio.gather(first, *waiting)
        return queued

    assert asyncio.run(scenario()) == 3
    assert order == ["two", "three", "four"]
    assert limiter.running == 0


def test_an_ask_cancelled_as_its_turn_arrives_hands_the_turn_on():
    order = []
    limiter = ask_limiter(30)

    async def scenario():
        limiter._running = 1  # stands for a running ask
        second = start(limiter, NamedPipeline(order), "two")
        await asyncio.sleep(0.05)
        third = start(limiter, NamedPipeline(order), "three")
        await asyncio.sleep(0.05)
        limiter._release()  # the turn is now "two"'s
        second.cancel()  # before it has resumed
        with pytest.raises(asyncio.CancelledError):
            await second
        await third

    asyncio.run(scenario())

    assert order == ["three"]
    assert limiter.running == 0


def test_queue_length_wait_and_run_time_are_logged_without_the_question(caplog):
    first_pipeline = BlockingPipeline()
    limiter = ask_limiter(30)

    async def scenario():
        first = start(limiter, first_pipeline, "secret one")
        await asyncio.to_thread(first_pipeline.started.wait, 5)
        second = start(limiter, BlockingPipeline(released=True), "secret two")
        await asyncio.sleep(0.05)
        first_pipeline.release.set()
        await first
        await second

    with caplog.at_level("INFO", logger="eai.mcp.server"):
        asyncio.run(scenario())

    assert "ask queued: position 1" in caplog.text
    assert "ask started: waited" in caplog.text
    assert "ask finished: ran" in caplog.text
    assert "secret" not in caplog.text


def test_a_waiting_ask_runs_after_the_running_one_was_abandoned_by_its_client():
    first_pipeline = BlockingPipeline()
    second_pipeline = BlockingPipeline(released=True)
    limiter = ask_limiter(30)

    async def scenario():
        first = start(limiter, first_pipeline, "one")
        await asyncio.to_thread(first_pipeline.started.wait, 5)
        second = start(limiter, second_pipeline, "two")
        await asyncio.sleep(0.05)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        calls_while_waiting = second_pipeline.calls
        first_pipeline.release.set()
        return calls_while_waiting, await asyncio.wait_for(second, 5)

    assert asyncio.run(scenario()) == (0, RESULT)
    assert limiter.running == 0


def test_two_calls_run_at_once_when_two_may_and_the_third_waits():
    pipelines = [BlockingPipeline(), BlockingPipeline(), BlockingPipeline(released=True)]
    limiter = CallLimiter("ask", Limits(time_limit=30, max_running=2, max_waiting=1))

    async def scenario():
        tasks = [start(limiter, pipeline, "why?") for pipeline in pipelines]
        await asyncio.to_thread(pipelines[1].started.wait, 5)
        state = (limiter.running, limiter.queue_length, pipelines[2].calls)
        pipelines[0].release.set()
        await asyncio.wait_for(tasks[2], 5)
        pipelines[1].release.set()
        await asyncio.gather(*tasks)
        return state

    assert asyncio.run(scenario()) == (2, 1, 0)
    assert limiter.running == 0


def test_any_function_runs_with_its_arguments_and_the_name_is_in_the_messages():
    limiter = CallLimiter("search", Limits(time_limit=0.2, max_running=1, max_waiting=0))
    release = threading.Event()

    def add(a, *, b):
        return a + b

    async def scenario():
        total = await limiter.run(add, 2, b=3)
        first = asyncio.create_task(limiter.run(release.wait, 5))
        await asyncio.sleep(0.05)
        with pytest.raises(ToolError, match="the search queue is full"):
            await limiter.run(add, 1, b=1)
        with pytest.raises(ToolError, match="the search took longer than 0.2 s"):
            await first
        release.set()
        await asyncio.to_thread(wait_until, lambda: limiter.running == 0)
        return total

    assert asyncio.run(scenario()) == 5


def test_the_decorator_limits_a_plain_function_by_its_name():
    release = threading.Event()
    limited = limited_by({"wait_for_release": Limits(30, max_running=1, max_waiting=0)})

    @limited
    def wait_for_release(seconds: float) -> bool:
        """Docstring the MCP SDK shows."""
        return release.wait(seconds)

    async def scenario():
        first = asyncio.create_task(wait_for_release(seconds=5))
        await asyncio.sleep(0.05)
        with pytest.raises(ToolError, match="the wait_for_release queue is full"):
            await wait_for_release(5)
        release.set()
        return await first

    assert asyncio.run(scenario()) is True
    assert wait_for_release.__name__ == "wait_for_release"
    assert wait_for_release.__doc__ == "Docstring the MCP SDK shows."
    assert list(inspect.signature(wait_for_release).parameters) == ["seconds"]


def test_a_function_without_an_entry_gets_the_default_limits():
    release = threading.Event()
    limited = limited_by({})

    @limited
    def other() -> None:
        release.wait(5)

    async def scenario():
        calls = [asyncio.create_task(other()) for _ in range(4)]  # 1 running, 3 waiting
        await asyncio.sleep(0.05)
        with pytest.raises(ToolError, match="the other queue is full"):
            await other()
        release.set()
        await asyncio.gather(*calls)

    asyncio.run(scenario())
