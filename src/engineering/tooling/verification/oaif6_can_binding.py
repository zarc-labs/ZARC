# SPDX-License-Identifier: Apache-2.0
"""Command surface for the candidate OAIF edition-6 CAN virtual binding exchange.

Thin forward over ``engineering.simulation.oaif6_can_binding``, whose documented
composition root is ``main(CandidateEnvironment)`` -- exactly what the isolated
script ``simulation/oaif6_can_binding_cli.py`` supplies, repeated here so the
capability is reachable through `zarc oaif oaif6-can-binding` instead of only by a
raw module path. The projected frame report, its ``acceptance NOT RUN`` token and
the binding refusals are emitted verbatim by the underlying module; this wrapper
adds no validation and rewrites nothing. The candidate consumer refuses without a
caller-provisioned, separately pinned verifier environment and never falls back to
the edition-5 authority.
"""
from __future__ import annotations

import argparse
import sys

from engineering.integration.oaif.edition6_candidate import CandidateEnvironment
from engineering.simulation import oaif6_can_binding as _target
from engineering.tooling import module_forward

TARGET = "engineering.simulation.oaif6_can_binding"


def main(argv: list[str] | None = None) -> int:
    # The parser is declared in the catalogued module itself because the unified
    # dispatcher's AST probe reads this file; only ``-h/--help`` is claimed here and
    # every token is forwarded unchanged to the target's own parser.
    parser = argparse.ArgumentParser(
        prog="python -m engineering oaif oaif6-can-binding",
        description="Forwards every argument to " + TARGET + "'s own option parser; "
                    "nothing is validated here.",
        add_help=False,
        allow_abbrev=False,
    )
    parser.add_argument("-h", "--help", action="store_true",
                        help="print " + TARGET + "'s own usage and exit")
    return module_forward.forward(TARGET, argv, lambda: _target.main(CandidateEnvironment), parser)


if __name__ == "__main__":
    raise SystemExit(main())
