"""A time limit and a one-at-a-time guard for the ask tool (Story 2.6.3, 2.6.7).

run_ask is a plain function, which the SDK runs in a worker thread, and a thread cannot be
stopped from outside. 2.6.2 measured that an abandoned ask (the client had gone) still ran to
the model call. So this does what can be done: the client is answered at the time limit or at
a disconnect, and the next ask does not start until the first one's thread has really ended, so
abandoned work cannot pile up on a small VM. The thread itself runs on until the model call
returns or hits the provider's timeout (llm.timeout in config.yml).

One ask may wait for the running one, inside its own time limit; a further one is refused.

anyio releases a CapacityLimiter slot when the waiting task is cancelled, while the thread
goes on (abandon_on_cancel), so a limiter of 1 would not cap abandoned threads; the guard here
is cleared by the thread itself, when it ends. A call cancelled before its thread started (all
of anyio's pool slots in use) clears the guard itself.
"""

import threading

import anyio
from mcp.server.mcpserver.exceptions import ToolError

from eai.mcp.server import tools

POLL_SECONDS = 0.05  # how often a waiting ask looks whether the running one has ended


class AskLimiter:
    def __init__(self, time_limit: float):
        self.time_limit = time_limit
        self._lock = threading.Lock()
        self._busy = False
        self._waiting = False

    @property
    def busy(self) -> bool:
        """True from the start of an ask until its thread has ended."""
        return self._busy

    @property
    def waiting(self) -> bool:
        """True while a second ask waits for the running one."""
        return self._waiting

    def _take_if_free(self) -> bool:
        """Call with the lock held."""
        if self._busy:
            return False
        self._busy = True
        return True

    async def _acquire(self) -> None:
        with self._lock:
            if not self._waiting and self._take_if_free():
                return
            if self._waiting:
                raise ToolError("an ask is running and another is waiting; try again later")
            self._waiting = True
        try:
            while True:
                await anyio.sleep(POLL_SECONDS)
                with self._lock:
                    if self._take_if_free():
                        return
        finally:
            with self._lock:
                self._waiting = False

    async def run(self, context, question: str, k: int | None, doc_type: str | None):
        started = dropped = False

        def work():
            nonlocal started
            with self._lock:
                if dropped:  # given up before this thread began; the guard is not ours
                    return None
                started = True
            try:
                return tools.run_ask(context, question, k, doc_type)
            finally:
                with self._lock:
                    self._busy = False

        try:
            with anyio.fail_after(self.time_limit):
                await self._acquire()
                try:
                    return await anyio.to_thread.run_sync(work, abandon_on_cancel=True)
                finally:
                    with self._lock:
                        if not started:
                            dropped = True
                            self._busy = False
        except TimeoutError:
            outcome = (
                "the work may still be running on the server" if started else "it did not start"
            )
            raise ToolError(
                f"the ask took longer than {self.time_limit:g} s and was given up; {outcome}"
            ) from None
