"""One error line for a command that cannot be set up (bad config.yml, a model that won't load)."""

from collections.abc import Iterator
from contextlib import contextmanager

from eai.text import one_line
from eai.vector_db.connect import VectorDBConnectionError


class SetupError(RuntimeError):
    """A step before the question failed; the message is one line, __cause__ has the error."""


@contextmanager
def setup_step(step: str) -> Iterator[None]:
    """Turns any failure inside into a SetupError that names the step.

    A VectorDBConnectionError passes through: it already has its own message.
    """
    try:
        yield
    except VectorDBConnectionError:
        raise
    except Exception as error:
        raise SetupError(f"could not {step} ({type(error).__name__}: {one_line(error)})") from error
