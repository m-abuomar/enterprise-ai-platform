"""PendingContext: the server set-up in a background thread (Story 2.4.4).

Fakes only: no Chroma, no models, no server process. A threading.Event holds the builder
back, so each case controls when the set-up finishes.
"""

import logging
import threading
from types import SimpleNamespace

import pytest

from eai.mcp.server.context import PendingContext, ServerStarting
from eai.mcp.server.tools import ToolError, tool_errors

ATTRIBUTES = ["config", "adapter", "llm", "pipeline"]
SETUP_TIMEOUT = 5


def make_context():
    return SimpleNamespace(config="config", adapter="adapter", llm="llm", pipeline="pipeline")


class HeldBuilder:
    """A builder that waits for release() and counts its calls."""

    def __init__(self, error=None):
        self.error = error
        self.calls = 0
        self._release = threading.Event()

    def __call__(self):
        self.calls += 1
        self._release.wait(SETUP_TIMEOUT)
        if self.error is not None:
            raise self.error
        return make_context()

    def release(self):
        self._release.set()


@pytest.fixture
def builder():
    held = HeldBuilder()
    yield held
    held.release()


def test_a_read_waits_for_the_setup_and_then_returns_the_value(builder):
    pending = PendingContext(builder, wait_seconds=SETUP_TIMEOUT)
    results = []
    reader = threading.Thread(target=lambda: results.append(pending.adapter))
    reader.start()
    reader.join(0.2)
    assert reader.is_alive()
    assert results == []

    builder.release()
    reader.join(SETUP_TIMEOUT)

    assert results == ["adapter"]


def test_all_four_attributes_return_their_values_after_the_setup(builder):
    pending = PendingContext(builder, wait_seconds=SETUP_TIMEOUT)
    builder.release()

    values = [getattr(pending, name) for name in ATTRIBUTES]

    assert values == ["config", "adapter", "llm", "pipeline"]


def test_the_builder_runs_once_however_often_it_is_read(builder):
    pending = PendingContext(builder, wait_seconds=SETUP_TIMEOUT)
    builder.release()

    for name in ATTRIBUTES * 3:
        getattr(pending, name)

    assert builder.calls == 1


@pytest.mark.parametrize("name", ATTRIBUTES)
def test_a_failed_setup_raises_the_same_error_from_every_attribute(name):
    held = HeldBuilder(error=RuntimeError("collection missing"))
    pending = PendingContext(held, wait_seconds=SETUP_TIMEOUT)
    held.release()

    with pytest.raises(RuntimeError, match="collection missing"):
        getattr(pending, name)


def test_a_failed_setup_is_logged_once(caplog):
    held = HeldBuilder(error=RuntimeError("collection missing"))
    with caplog.at_level(logging.ERROR, logger="eai.mcp.server"):
        pending = PendingContext(held, wait_seconds=SETUP_TIMEOUT)
        held.release()
        pending._thread.join(SETUP_TIMEOUT)
        for name in ATTRIBUTES * 2:
            with pytest.raises(RuntimeError):
                getattr(pending, name)

    lines = [record.getMessage() for record in caplog.records]
    assert [line for line in lines if "cannot start" in line] == [
        "cannot start: RuntimeError: collection missing"
    ]


def test_wait_zero_fails_at_once_while_the_setup_runs_and_works_afterwards(builder):
    pending = PendingContext(builder, wait_seconds=0)

    with pytest.raises(ServerStarting, match="still starting; retry later"):
        getattr(pending, "adapter")

    builder.release()
    pending._thread.join(SETUP_TIMEOUT)
    assert pending.adapter == "adapter"


def test_a_read_times_out_with_a_readable_message(builder):
    pending = PendingContext(builder, wait_seconds=0.05)

    with pytest.raises(ServerStarting, match=r"not finished after 0\.05 s; retry later"):
        getattr(pending, "config")


def test_a_read_after_a_timeout_works_once_the_setup_has_finished(builder):
    pending = PendingContext(builder, wait_seconds=0.05)
    with pytest.raises(ServerStarting):
        getattr(pending, "config")

    builder.release()
    pending._thread.join(SETUP_TIMEOUT)

    assert pending.config == "config"


def test_the_fail_fast_error_is_readable_through_tool_errors(builder):
    pending = PendingContext(builder, wait_seconds=0)

    with pytest.raises(ToolError, match="ServerStarting: the server is still starting"):
        with tool_errors():
            getattr(pending, "adapter")


def test_the_timeout_error_is_readable_through_tool_errors(builder):
    pending = PendingContext(builder, wait_seconds=0.05)

    with pytest.raises(ToolError, match=r"ServerStarting: .* not finished after 0\.05 s"):
        with tool_errors():
            getattr(pending, "adapter")
