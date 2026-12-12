"""Report real native runner stage boundaries in the calling execution context."""
# SPDX-License-Identifier: MIT
from contextlib import contextmanager
from contextvars import ContextVar

_observer = ContextVar("native_progress_observer", default=None)


@contextmanager
def observe_progress(observer):
    token = _observer.set(observer)
    try:
        yield
    finally:
        _observer.reset(token)


def stage(name):
    """Report entry to a real stage, never percentage or simulator time."""
    observer = _observer.get()
    if observer is not None:
        observer(name)
