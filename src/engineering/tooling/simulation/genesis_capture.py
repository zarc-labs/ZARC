# SPDX-License-Identifier: Apache-2.0
"""Command surface for the retained Genesis central-capture inspector.

Thin forward over ``engineering.simulation.genesis_capture``: the round census and
the ``producer_authenticity NOT_ESTABLISHED`` and ``acceptance NOT RUN`` tokens in
its JSON come verbatim from that module's own parser and inspector; this wrapper
adds no validation and rewrites nothing. The command reads retained UART capture
bytes only -- it never starts Renode, a guest or a network -- and exit 2 means the
module refused its input, not that any native observation failed.
"""
from __future__ import annotations

import argparse
import sys

from engineering.simulation import genesis_capture as _target
from engineering.tooling import module_forward

TARGET = "engineering.simulation.genesis_capture"


def main(argv: list[str] | None = None) -> int:
    # The parser is declared in the catalogued module itself because the unified
    # dispatcher's AST probe reads this file; only ``-h/--help`` is claimed here and
    # every token is forwarded unchanged to the target's own parser.
    parser = argparse.ArgumentParser(
        prog="python -m engineering simulation genesis-capture",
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
