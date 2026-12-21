"""A time limit and a one-at-a-time guard for the ask tool (Story 2.6.3).

run_ask is a plain function, which the SDK runs in a worker thread, and a thread cannot be
stopped from outside. 2.6.2 measured that an abandoned ask (the client had gone) still ran to
the model call. So this does what can be done: the client is answered at the time limit or at
a disconnect, and a second ask is refused until the first one's thread has really ended, so
abandoned work cannot pile up on a small VM. The thread itself runs on until the model call
returns or hits the provider's timeout (llm.timeout in config.yml).

anyio releases a CapacityLimiter slot when the waiting task is cancelled, while the thread
goes on (abandon_on_cancel), so a limiter of 1 would not cap abandoned threads; the guard here
is cleared by the thread itself, when it ends.

Known edge, not covered by a test: a call cancelled while it still waits for a free slot in
anyio's thread pool never starts its work, so the guard would stay busy. The pool has 40
slots by default, so this needs 40 other threads busy at once.
"""

import threading

import anyio
from mcp.server.mcpserver.exceptions import ToolError

from eai.mcp.server import tools


class AskLimiter:
    def __init__(self, time_limit: float):
        self.time_limit = time_limit
        self._lock = threading.Lock()
        self._busy = False

    @property
    def busy(self) -> bool:
        """True from the start of an ask until its thread has ended."""
        return self._busy

    async def run(self, context, question: str, k: int | None, doc_type: str | None):
        with self._lock:
            if self._busy:
                raise ToolError("an ask is still running; try again when it has finished")
            self._busy = True

        def work():
            try:
                return tools.run_ask(context, question, k, doc_type)
            finally:
                with self._lock:
                    self._busy = False

        try:
            with anyio.fail_after(self.time_limit):
                return await anyio.to_thread.run_sync(work, abandon_on_cancel=True)
        except TimeoutError:
            raise ToolError(
                f"the ask took longer than {self.time_limit:g} s and was given up; "
                "the work may still be running on the server"
            ) from None
