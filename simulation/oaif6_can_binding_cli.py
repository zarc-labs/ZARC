"""Composition root for the candidate OAIF CAN virtual binding command."""
# SPDX-License-Identifier: Apache-2.0
from engineering.integration.oaif.edition6_candidate import CandidateEnvironment
from engineering.simulation.oaif6_can_binding import main


if __name__ == "__main__":
    raise SystemExit(main(CandidateEnvironment))
