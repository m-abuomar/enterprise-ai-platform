"""--ready-file: the file exists only once the set-up has succeeded (Story 2.6.7).

Fakes only: no Chroma, no models, no server process.
"""

import threading
from types import SimpleNamespace

from eai.mcp.server import app as app_module
from eai.mcp.server.context import PendingContext

TIMEOUT = 5


def wait_for_setup(pending):
    assert pending._done.wait(TIMEOUT)


def test_on_ready_runs_after_a_successful_setup():
    calls = []
    pending = PendingContext(SimpleNamespace, TIMEOUT, on_ready=lambda: calls.append("ready"))
    wait_for_setup(pending)

    assert calls == ["ready"]


def test_on_ready_does_not_run_after_a_failed_setup():
    calls = []

    def builder():
        raise RuntimeError("no index")

    pending = PendingContext(builder, TIMEOUT, on_ready=lambda: calls.append("ready"))
    wait_for_setup(pending)

    assert calls == []


def test_a_ready_file_that_cannot_be_written_does_not_fail_the_setup(tmp_path):
    ready_file = tmp_path / "missing-folder" / "ready"
    pending = PendingContext(
        lambda: SimpleNamespace(config="config"), TIMEOUT, on_ready=ready_file.touch
    )

    assert pending.config == "config"


def test_main_removes_a_stale_file_and_writes_it_after_the_setup(tmp_path, monkeypatch):
    ready_file = tmp_path / "ready"
    ready_file.touch()
    release = threading.Event()
    seen = {}

    def builder():
        release.wait(TIMEOUT)
        return SimpleNamespace()

    class Server:
        def run(self):
            seen["during_setup"] = ready_file.exists()
            release.set()
            wait_for_setup(seen["context"])
            seen["after_setup"] = ready_file.exists()

    def create_server(context, ask_time_limit):
        seen["context"] = context
        return Server()

    monkeypatch.setattr(app_module, "build_context", builder)
    monkeypatch.setattr(app_module, "create_server", create_server)

    assert app_module.main(["--ready-file", str(ready_file)]) == 0
    assert seen["during_setup"] is False
    assert seen["after_setup"] is True
