"""A time limit, a first-come queue and one running ask at a time (Story 2.6.3, 2.6.7).

run_ask is a plain function, which the SDK runs in a worker thread, and a thread cannot be
stopped from outside. 2.6.2 measured that an abandoned ask (the client had gone) still ran to
the model call. So this does what can be done: the client is answered at the time limit or at
a disconnect, and the next ask does not start until the running one's thread has really ended,
so abandoned work cannot pile up on a small VM. The thread itself runs on until the model call
returns or hits the provider's timeout (llm.timeout in config.yml).

Up to max_waiting further asks wait in arrival order, each inside its own time limit; when the
queue is full an ask is refused. A waiting ask uses no worker thread: it sleeps on an event
that the finishing thread sets. Queue length, wait time and run time go to the log; the
question never does.

anyio releases a CapacityLimiter slot when the waiting task is cancelled, while the thread
goes on (abandon_on_cancel), so a limiter of 1 would not cap abandoned threads; the guard here
is passed on by the thread itself, when it ends. A call cancelled before its thread started
(all of anyio's pool slots in use) passes it on itself.
"""

import logging
import threading
import time
from collections import deque

import anyio
from anyio import from_thread
from anyio.lowlevel import current_token
from mcp.server.mcpserver.exceptions import ToolError

from eai.mcp.server import tools

DEFAULT_MAX_WAITING = 3

log = logging.getLogger("eai.mcp.server")


class _Ticket:
    """One waiting ask. Created inside the event loop that will wait on it."""

    def __init__(self):
        self.event = anyio.Event()
        self.token = current_token()
        self.granted = False

    def wake(self) -> None:
        """Set the event, from the loop itself or from a worker thread."""
        if current_token_or_none() == self.token:
            self.event.set()
            return
        try:
            from_thread.run_sync(self.event.set, token=self.token)
        except RuntimeError:  # the loop has closed: the server is stopping
            log.info("ask queue: the server is stopping, a waiting ask was not woken")


def current_token_or_none():
    try:
        return current_token()
    except RuntimeError:  # not inside an event loop
        return None


class AskLimiter:
    def __init__(self, time_limit: float, max_waiting: int = DEFAULT_MAX_WAITING):
        self.time_limit = time_limit
        self.max_waiting = max_waiting
        self._lock = threading.Lock()
        self._busy = False
        self._queue: deque[_Ticket] = deque()

    @property
    def busy(self) -> bool:
        """True from the start of an ask until its thread has ended."""
        return self._busy

    @property
    def queue_length(self) -> int:
        """Asks waiting for the running one."""
        return len(self._queue)

    def _release(self) -> None:
        """Pass the guard to the oldest waiting ask, or free it."""
        with self._lock:
            if not self._queue:
                self._busy = False
                return
            ticket = self._queue.popleft()
            ticket.granted = True  # busy stays True: the guard is now this ticket's
        ticket.wake()

    async def _acquire(self) -> None:
        with self._lock:
            if not self._busy:
                self._busy = True
                return
            if len(self._queue) >= self.max_waiting:
                log.warning("ask refused: the queue is full (%d waiting)", len(self._queue))
                raise ToolError("an ask is running and the queue is full; try again later")
            ticket = _Ticket()
            self._queue.append(ticket)
            log.info("ask queued: position %d", len(self._queue))
        try:
            await ticket.event.wait()
        except BaseException:  # cancelled or timed out while waiting
            with self._lock:
                granted = ticket.granted
                if not granted:
                    self._queue.remove(ticket)
            if granted:  # the guard arrived as this ask gave up: hand it on
                self._release()
            raise

    async def run(self, context, question: str, k: int | None, doc_type: str | None):
        arrived = time.monotonic()
        started_at = None
        dropped = False

        def work():
            nonlocal started_at
            with self._lock:
                if dropped:  # given up before this thread began; the guard is not ours
                    return None
                started_at = time.monotonic()
            log.info("ask started: waited %.2f s", started_at - arrived)
            try:
                return tools.run_ask(context, question, k, doc_type)
            finally:
                log.info(
                    "ask finished: ran %.2f s, %d waiting",
                    time.monotonic() - started_at,
                    self.queue_length,
                )
                self._release()

        try:
            with anyio.fail_after(self.time_limit):
                await self._acquire()
                try:
                    return await anyio.to_thread.run_sync(work, abandon_on_cancel=True)
                finally:
                    with self._lock:
                        never_started = started_at is None
                        dropped = never_started
                    if never_started:
                        self._release()
        except TimeoutError:
            if started_at is None:
                outcome = "it did not start"
            else:
                outcome = "the work may still be running on the server"
            log.warning("ask gave up after %.2f s: %s", time.monotonic() - arrived, outcome)
            raise ToolError(
                f"the ask took longer than {self.time_limit:g} s and was given up; {outcome}"
            ) from None
