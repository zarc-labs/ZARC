# SPDX-License-Identifier: Apache-2.0
"""Repository engineering tools, grouped by responsibility.

`run_bounded` lives here because the gates are spread across several packages and every
one of them starts external processes. A gate that waits forever has no verdict: a hung
`git`, `ssh-keygen` or emulator turns a local run into an unexplained stall and a CI job
into a wall-clock cancellation with no reason code. The helper makes a timeout the
default rather than a per-call decision, and refuses to run a process at all when a
caller explicitly opts out of one.
"""
from __future__ import annotations

import subprocess

# Generous for the operations the gates actually run (git over a 37 MB history,
# signature checks) and small enough that a stall is reported inside the job that
# caused it instead of by the workflow's own limit. A caller that needs longer says so
# at the call site, which is the point: the budget becomes a reviewed number.
DEFAULT_PROCESS_TIMEOUT_SECONDS = 120


def run_bounded(command, *, timeout=DEFAULT_PROCESS_TIMEOUT_SECONDS, **kwargs):
    """`subprocess.run` with a mandatory positive timeout.

    `timeout=None` is refused rather than honoured: an unbounded child process is the
    defect this helper exists to prevent, so a caller cannot ask for it by accident.
    """
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
        raise ValueError(
            f"refusing to start {command!r} unbounded: timeout must be a positive number "
            f"of seconds, got {timeout!r}")
    kwargs["timeout"] = timeout
    return subprocess.run(command, **kwargs)


def output_bounded(command, *, timeout=DEFAULT_PROCESS_TIMEOUT_SECONDS, **kwargs):
    """Bounded replacement for `subprocess.check_output`, returning decoded stdout."""
    kwargs.setdefault("capture_output", True)
    kwargs.setdefault("text", True)
    kwargs.setdefault("check", True)
    return run_bounded(command, timeout=timeout, **kwargs).stdout


__all__ = ["DEFAULT_PROCESS_TIMEOUT_SECONDS", "output_bounded", "run_bounded"]
