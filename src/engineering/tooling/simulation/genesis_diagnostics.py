# SPDX-License-Identifier: Apache-2.0
"""Command surface for the read-only Genesis round diagnostics analyzer.

Thin forward over ``engineering.simulation.genesis_diagnostics``: the round
summaries, allocation correlations, limitation list and the ``NOT_ESTABLISHED`` /
``NOT RUN`` provenance and acceptance tokens are emitted verbatim by that module's
own parser and analyzer; this wrapper adds no validation and rewrites nothing.
Exit 2 is the module's structured refusal JSON (``status: REFUSED``) on stderr --
a diagnostic observation report under deterministic read-only rules, never an
acceptance decision.
"""
from __future__ import annotations

import argparse
import sys

from engineering.simulation import genesis_diagnostics as _target
from engineering.tooling import module_forward

TARGET = "engineering.simulation.genesis_diagnostics"


def main(argv: list[str] | None = None) -> int:
    # The parser is declared in the catalogued module itself because the unified
    # dispatcher's AST probe reads this file; only ``-h/--help`` is claimed here and
    # every token is forwarded unchanged to the target's own parser.
    parser = argparse.ArgumentParser(
        prog="python -m engineering simulation genesis-diagnostics",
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
