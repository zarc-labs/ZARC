# SPDX-License-Identifier: Apache-2.0
"""Forward one registered `zarc` command to another module's own argument parser.

The catalog in `engineering/tooling/catalog.py` can only register modules under
`src/engineering/tooling/`, while several Genesis and OAIF edition-6 capabilities
live in their product packages and already carry complete `argparse` front ends.
This helper is the shared seam: a registered wrapper keeps the underlying module's
option spelling, JSON output, refusal texts and exit codes verbatim, and adds no
validation, no report and no status token of its own. Two things happen here:

* the wrapper's parser (built locally so the unified dispatcher's AST probe sees it,
  then handed in here) claims ``-h/--help``; the request is forwarded so the target's
  own parser prints the real option list instead of dispatcher fallback prose.
* every other token is handed to the target parser in its original order, and a
  ``SystemExit`` raised by ``argparse`` (help printed, usage error) is normalized
  into the process exit code the wrapper returns.

A wrapper using this seam can only ever report what its target module actually
runs; it cannot make an absent executor look present.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import sys


def forward(target: str, argv: Sequence[str] | None, handler: Callable[[], int | None],
            parser: argparse.ArgumentParser) -> int:
    """Run ``handler`` with ``target``'s own parser seeing exactly the caller's tokens.

    ``target`` names the module whose ``main`` owns the options; ``handler`` invokes
    that ``main``; ``parser`` is the wrapper's pass-through front end, of which only
    the ``-h/--help`` flag is claimed here. Exit codes and printed output are the
    target's.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    known, _unclaimed = parser.parse_known_args(args)
    saved = sys.argv
    sys.argv = [target, *(["-h"] if known.help else args)]
    try:
        outcome = handler()
    except SystemExit as request:
        outcome = request.code
    finally:
        sys.argv = saved
    if outcome is None:
        return 0
    return outcome if isinstance(outcome, int) else 1
