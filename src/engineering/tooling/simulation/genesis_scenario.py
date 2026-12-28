# SPDX-License-Identifier: Apache-2.0
"""Command surface for the Genesis virtual-bench scenario evaluator.

Thin forward over ``engineering.simulation.genesis_scenario``: the checkpoint
evaluation, its ``MATCH``/``MISMATCH`` verdict and the ``NOT_ESTABLISHED`` and
``NOT RUN`` status tokens are produced verbatim by that module's own parser and
report code; this wrapper adds no validation and rewrites nothing. Exit 0 is the
module's matching-verdict path only; refusals and non-matching verdicts exit 2,
which is a scenario observation disposition, never product acceptance.
"""
from __future__ import annotations

import argparse
import sys

from engineering.simulation import genesis_scenario as _target
from engineering.tooling import module_forward

TARGET = "engineering.simulation.genesis_scenario"


def main(argv: list[str] | None = None) -> int:
    # The parser is declared in the catalogued module itself because the unified
    # dispatcher's AST probe reads this file; only ``-h/--help`` is claimed here and
    # every token is forwarded unchanged to the target's own parser.
    parser = argparse.ArgumentParser(
        prog="python -m engineering simulation genesis-scenario",
        description="Forwards every argument to " + TARGET + "'s own option parser; "
                    "nothing is validated here.",
        add_help=False,
        allow_abbrev=False,
    )
    parser.add_argument("-h", "--help", action="store_true",
                        help="print " + TARGET + "'s own usage and exit")
    return module_forward.forward(TARGET, argv, _target.main, parser)


if __name__ == "__main__":
    raise SystemExit(main())
