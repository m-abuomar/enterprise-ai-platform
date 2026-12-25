"""A time limit, a first-come queue and a cap on running calls (Story 2.6.3, 2.6.7).

The tool functions are plain functions, which run in a worker thread, and a thread cannot be
stopped from outside. 2.6.2 measured that an abandoned ask (the client had gone) still ran to
the model call. So this does what can be done: the client is answered at the time limit or at
a disconnect, and the place a call holds is not given away until its thread has really ended,
so abandoned work cannot pile up on a small VM. The thread of an ask runs on until the model
call returns or hits the provider's timeout (llm.timeout in config.yml).

One CallLimiter guards one tool. Up to max_running calls run at once, up to max_waiting more
wait in arrival order, each inside its own time limit, and a further one is refused. A waiting
call uses no worker thread: it sleeps on an event that a finishing thread sets. Queue length,
wait time and run time go to the log; the arguments never do.

anyio releases a CapacityLimiter slot when the waiting task is cancelled, while the thread
goes on (abandon_on_cancel), so that limiter would not cap abandoned threads; the place here
is passed on by the thread itself, when it ends. A call cancelled before its thread started
(all of anyio's pool slots in use) passes it on itself.
"""

import functools
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass

import anyio
from anyio import from_thread
from anyio.lowlevel import current_token
from mcp.server.mcpserver.exceptions import ToolError

log = logging.getLogger("eai.mcp.server")


class _Ticket:
    """One waiting call. Created inside the event loop that will wait on it."""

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
            log.info("queue: the server is stopping, a waiting call was not woken")


def current_token_or_none():
    try:
        return current_token()
    except RuntimeError:  # not inside an event loop
        return None


@dataclass(frozen=True)
class Limits:
    """The limits of one tool. time_limit is in seconds and includes the wait."""

    time_limit: float
    max_running: int
    max_waiting: int


# For a tool with no entry of its own. Chosen, not measured. The time limit includes the wait
# in the queue and, for an early call, the set-up; it has to stay under the client's own ask
# timeout (300 s) so the client sees the server's error. One running call, for a small VM.
DEFAULT_LIMITS = Limits(time_limit=240.0, max_running=1, max_waiting=3)


class CallLimiter:
    def __init__(self, name: str, limits: Limits):
        self.name = name
        self.limits = limits
        self._lock = threading.Lock()
        self._running = 0
        self._queue: deque[_Ticket] = deque()

    @property
    def running(self) -> int:
        """Places taken: a call holds one from its start until its thread has ended."""
        with self._lock:
            return self._running

    @property
    def queue_length(self) -> int:
        """Calls waiting for a place."""
        with self._lock:
            return len(self._queue)

    def _release(self) -> None:
        """Pass a place to the oldest waiting call, or free it."""
        with self._lock:
            if not self._queue:
                self._running -= 1
                return
            ticket = self._queue.popleft()
            ticket.granted = True  # running is unchanged: the place is now this ticket's
        ticket.wake()

    async def _acquire(self) -> None:
        with self._lock:
            if self._running < self.limits.max_running:
                self._running += 1
                return
            if len(self._queue) >= self.limits.max_waiting:
                log.warning(
                    "%s refused: the queue is full (%d waiting)", self.name, len(self._queue)
                )
                raise ToolError(f"the {self.name} queue is full; try again later")
            ticket = _Ticket()
            self._queue.append(ticket)
            log.info("%s queued: position %d", self.name, len(self._queue))
        try:
            await ticket.event.wait()
        except BaseException:  # cancelled or timed out while waiting
            with self._lock:
                granted = ticket.granted
                if not granted:
                    self._queue.remove(ticket)
            if granted:  # the place arrived as this call gave up: hand it on
                self._release()
            raise

    async def run(self, func, /, *args, **kwargs):
        """Run func(*args, **kwargs) in a worker thread, inside the limits."""
        arrived = time.monotonic()
        started_at = None
        dropped = False

        def work():
            nonlocal started_at
            with self._lock:
                if dropped:  # given up before this thread began; the place is not ours
                    return None
                started_at = time.monotonic()
            log.info("%s started: waited %.2f s", self.name, started_at - arrived)
            try:
                return func(*args, **kwargs)
            finally:
                ran = time.monotonic() - started_at
                log.info("%s finished: ran %.2f s, %d waiting", self.name, ran, self.queue_length)
                self._release()

        try:
            with anyio.fail_after(self.limits.time_limit):
                await self._acquire()
                try:
                    return await anyio.to_thread.run_sync(work, abandon_on_cancel=True)
                finally:
                    with self._lock:
                        dropped = started_at is None
                    if dropped:
                        self._release()
        except TimeoutError:
            if started_at is None:
                outcome = "it did not start"
            else:
                outcome = "the work may still be running on the server"
            waited = time.monotonic() - arrived
            log.warning("%s gave up after %.2f s: %s", self.name, waited, outcome)
            raise ToolError(
                f"the {self.name} took longer than {self.limits.time_limit:g} s "
                f"and was given up; {outcome}"
            ) from None


def limited_by(limits: dict[str, Limits]):
    """A decorator that runs a plain tool function under its own CallLimiter.

    The function's name picks its Limits from `limits`, or DEFAULT_LIMITS. The returned
    coroutine keeps the name, docstring and arguments, which the MCP SDK reads.
    """

    def limited(func):
        limiter = CallLimiter(func.__name__, limits.get(func.__name__, DEFAULT_LIMITS))

        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            return await limiter.run(func, *args, **kwargs)

        return wrapper

    return limited
