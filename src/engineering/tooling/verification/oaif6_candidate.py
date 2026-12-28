# SPDX-License-Identifier: Apache-2.0
"""Command surface for the offline OAIF edition-6 candidate bundle consumer.

Thin forward over ``engineering.integration.oaif.edition6_candidate``: the bundle
summary, the ``REFUSED`` status JSON and the authority block carried verbatim in its
output (``consumer_cutover NOT_AUTHORIZED``, ``normative_admission NOT_APPROVED``,
``rights_clearance NOT_RECORDED``, ``release_authorization NOT_GRANTED``,
``independent_review NOT RUN``) are produced by that module itself; this wrapper
adds no validation and rewrites nothing. The caller must provision the separate
verifier environment from the pinned revision -- nothing is downloaded or installed
here, and exit 2 is the module's structured refusal, never a silent pass.
"""
from __future__ import annotations

import argparse
import sys

from engineering.integration.oaif import edition6_candidate as _target
from engineering.tooling import module_forward

TARGET = "engineering.integration.oaif.edition6_candidate"


def main(argv: list[str] | None = None) -> int:
    # The parser is declared in the catalogued module itself because the unified
    # dispatcher's AST probe reads this file; only ``-h/--help`` is claimed here and
    # every token is forwarded unchanged to the target's own parser.
    parser = argparse.ArgumentParser(
        prog="python -m engineering oaif oaif6-candidate",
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
