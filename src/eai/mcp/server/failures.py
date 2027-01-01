"""Backend failures as errors the MCP client can read. The SDK sends only a generic message for
an unhandled exception. Used by tools.py and resources.py, each with its own error type."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator

from eai.text import one_line


@contextlib.contextmanager
def readable_errors(error_type: type[Exception], *passthrough: type[Exception]) -> Iterator[None]:
    """Re-raise a failure as `error_type`. That type and the passthrough types are left alone."""
    try:
        yield
    except (error_type, *passthrough):
        raise
    except NotImplementedError as exc:
        raise error_type("this backend does not support the operation") from exc
    except Exception as exc:
        raise error_type(f"{type(exc).__name__}: {one_line(exc)}") from exc
