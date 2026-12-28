# SPDX-License-Identifier: Apache-2.0
"""Command surface for the selected OAIF edition-6 ZARC data projections.

Thin forward over ``engineering.integration.oaif.edition6_data_projection``: the
projection JSON -- including its ``source_authenticity NOT_ESTABLISHED``,
``delivery NOT RUN`` and ``acceptance NOT RUN`` tokens -- and every refusal are
produced verbatim by that module's own parser and projection code; this wrapper
adds no validation and rewrites nothing. The exported artifact is a ZARC
interchange record, not a KUKSA RPC, VISS message or uProtocol envelope, and the
command refuses outright when the separately pinned candidate verifier environment
is absent rather than reporting a projection it did not compute.
"""
from __future__ import annotations

import argparse
import sys

from engineering.integration.oaif import edition6_data_projection as _target
from engineering.tooling import module_forward

TARGET = "engineering.integration.oaif.edition6_data_projection"


def main(argv: list[str] | None = None) -> int:
    # The parser is declared in the catalogued module itself because the unified
    # dispatcher's AST probe reads this file; only ``-h/--help`` is claimed here and
    # every token is forwarded unchanged to the target's own parser.
    parser = argparse.ArgumentParser(
        prog="python -m engineering oaif oaif6-data-projection",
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
