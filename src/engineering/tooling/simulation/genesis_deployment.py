# SPDX-License-Identifier: Apache-2.0
"""Command surface for the Genesis zonal deployment configuration binder.

Thin forward over ``engineering.simulation.genesis_deployment``: the allocation
plan JSON, including its ``network_execution NOT RUN``, ``deployment NOT RUN`` and
``acceptance NOT RUN`` tokens, is produced verbatim by that module's own parser and
binder; this wrapper adds no validation and rewrites nothing. The report is a
configuration-only handoff -- it starts no process and loads no artifact -- and
exit 2 is the module refusing an unpinnable or inconsistent input set.
"""
from __future__ import annotations

import argparse
import sys

from engineering.simulation import genesis_deployment as _target
from engineering.tooling import module_forward

TARGET = "engineering.simulation.genesis_deployment"


def main(argv: list[str] | None = None) -> int:
    # The parser is declared in the catalogued module itself because the unified
    # dispatcher's AST probe reads this file; only ``-h/--help`` is claimed here and
    # every token is forwarded unchanged to the target's own parser.
    parser = argparse.ArgumentParser(
        prog="python -m engineering simulation genesis-deployment",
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
