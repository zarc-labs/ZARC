# SPDX-License-Identifier: Apache-2.0
"""Command surface for the Genesis virtual-lab replacement rollback supervisor.

Thin forward over ``engineering.simulation.genesis_virtual_replacement``: the slot
report, the ``BASELINE_HEALTH_RESTORED``/``ROLLBACK_NOT_ESTABLISHED`` state and the
``acceptance NOT RUN`` token are produced verbatim by that module's own supervisor
code; this wrapper adds no validation and rewrites nothing. The supervisor runs
separately pinned virtual image sets under an operator-pinned session script and
still reports a software replacement only -- no OTA protocol, physical deployment
or acceptance decision is implied by any exit code.
"""
from __future__ import annotations

import argparse
import sys

from engineering.simulation import genesis_virtual_replacement as _target
from engineering.tooling import module_forward

TARGET = "engineering.simulation.genesis_virtual_replacement"


def main(argv: list[str] | None = None) -> int:
    # The parser is declared in the catalogued module itself because the unified
    # dispatcher's AST probe reads this file; only ``-h/--help`` is claimed here and
    # every token is forwarded unchanged to the target's own parser.
    parser = argparse.ArgumentParser(
        prog="python -m engineering simulation genesis-virtual-replacement",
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
