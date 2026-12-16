"""Report real native runner stage boundaries in the calling execution context."""
# SPDX-License-Identifier: Apache-2.0
from contextlib import contextmanager
from contextvars import ContextVar

_observer = ContextVar("native_progress_observer", default=None)
_control = ContextVar("native_control_observer", default=None)


@contextmanager
def observe_progress(observer, control=None):
    token = _observer.set(observer)
    control_token = _control.set(control)
    try:
        yield
    finally:
        _control.reset(control_token)
        _observer.reset(token)


def stage(name):
    """Report entry to a real stage, never percentage or simulator time."""
    observer = _observer.get()
    if observer is not None:
        observer(name)


def control_observer():
    """Only the calling coordinator can opt into a private native monitor."""
    return _control.get()
