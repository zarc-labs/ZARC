"""Bounded allocation of benign startup/operation/shutdown fault cases (ZARC-ADOPT-050).

The existing functional fixtures already assert contained behaviour for selected
operational faults (sensor unavailability, host process timeout, pool exhaustion,
restart). This module completes the *allocation* limb: it declares a benign fault
case for each admitted lifecycle phase, fixes the expected containment outcome for
every case, and verifies that an observed run realised exactly those outcomes.

A case is benign only when its expected outcome is drawn from the closed containment
vocabulary below. A case whose expected outcome is unbounded, or an observation that
reports an unbounded or unexpected result, is refused and surfaced -- it is never
quietly treated as a pass, and missing evidence is never represented as realised.

This is a functional allocation and verification model. It does not run hardware in
the loop, does not observe a real target, and grants no acceptance: the independent
HIL expected/actual report remains a separate obligation.
"""
# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
import re

from .closed_loop_scenario import run_scenario

PHASES = ("STARTUP", "OPERATION", "SHUTDOWN")
# Closed containment vocabulary. Every expected outcome must be one of these; an
# outcome outside this set is unbounded and can never be allocated as benign.
CONTAINMENT = ("ZERO_DRIVE", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "TIMEOUT",
               "FAILED_CONTAINED", "RESTART_BOUNDED", "REVIEW_REQUIRED")
# Outcomes that denote unbounded or over-claimed behaviour. They are never benign
# and are refused wherever they appear, including as an observed result.
UNBOUNDED = ("UNBOUNDED", "LOSS_OF_CONTROL", "ACCEPTED", "UNRECOVERABLE")
MAX_CASES = 64
_IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identity(value):
    require(type(value) is str and _IDENTITY.fullmatch(value) is not None,
            "allocated identity required")
    return value


@dataclass(frozen=True)
class FaultCase:
    """One benign fault allocated to one lifecycle phase with a fixed expectation."""

    phase: str
    fault_id: str
    expected_outcome: str
    independent_progress: bool

    def __post_init__(self):
        require(self.phase in PHASES, "fault case phase must be admitted")
        identity(self.fault_id)
        require(self.expected_outcome in CONTAINMENT,
                "expected outcome must be a benign containment token")
        require(type(self.independent_progress) is bool,
                "independent-progress requirement must be declared")


class FaultCaseMatrix:
    """One serialized owner's benign fault allocation across the lifecycle phases.

    The matrix is complete only when every admitted phase carries at least one case
    and no (phase, fault) pair is allocated twice. Verification is exact: a case is
    realised only when the observed outcome equals its declared containment token,
    and a missing or unexpected observation is a gap, never a pass.
    """

    def __init__(self, cases):
        require(type(cases) is tuple and 1 <= len(cases) <= MAX_CASES,
                "bounded fault case inventory required")
        seen = set()
        phases = set()
        for case in cases:
            require(type(case) is FaultCase, "invalid fault case allocation")
            key = (case.phase, case.fault_id)
            require(key not in seen, "duplicate fault case allocation")
            seen.add(key)
            phases.add(case.phase)
        missing = [phase for phase in PHASES if phase not in phases]
        require(not missing, "every lifecycle phase requires a benign fault case")
        self._cases = cases

    def cases(self):
        return self._cases

    def verify(self, observations):
        """Adjudicate the allocation claim against observed containment outcomes.

        ``observations`` maps ``(phase, fault_id)`` to an observed outcome token.
        Each allocated case is realised only on an exact containment match; a case
        with no observation is MISSING and an observation outside the containment
        vocabulary (or an unbounded token) is a gap. The verdict never asserts
        acceptance and never runs hardware in the loop.
        """
        require(type(observations) is dict, "observation inventory required")
        rows = []
        realised = True
        for case in self._cases:
            key = (case.phase, case.fault_id)
            if key not in observations:
                status = "MISSING"
                realised = False
            elif observations[key] in UNBOUNDED:
                status = "UNBOUNDED"
                realised = False
            elif observations[key] != case.expected_outcome:
                status = "MISMATCH"
                realised = False
            else:
                status = "REALIZED"
            rows.append({"phase": case.phase, "fault_id": case.fault_id,
                         "expected_outcome": case.expected_outcome,
                         "observed_outcome": observations.get(key),
                         "independent_progress": case.independent_progress,
                         "status": status})
        return {"schema": "zarc.fault-case-verification/1", "requirement": "ZARC-ADOPT-050",
                "cases": rows, "result": "REALIZED" if realised else "GAP",
                "hardware_in_the_loop": "NOT RUN", "independent_report": "NOT RUN",
                "acceptance": "NOT RUN"}


def sensor_unavailability_containment(scenario):
    """Return the containment outcome the functional fixture realises for a sensor fault.

    This grounds the OPERATION phase allocation in the real closed-loop fixture: a
    sensor-unavailable step must produce a zero acceleration command with an
    unavailable sensor reading. It returns ``ZERO_DRIVE`` when that containment is
    observed, ``UNBOUNDED`` when a sensor fault is exercised but left uncontained,
    and ``NOT_DEMONSTRATED`` when the scenario never exercises the fault. The last
    two are never a pass: an uncontained or unexercised result is surfaced, not
    quietly treated as realised containment.
    """
    record = run_scenario(scenario)["record"]
    for frame in record["frames"]:
        signals = {row["id"]: row for row in frame["signals"]}
        sensor = signals.get("Zarc.Bench.SensorSpeed")
        command = signals.get("Zarc.Bench.AccelerationCommand")
        if sensor is not None and sensor["quality"] == "UNAVAILABLE":
            if command is not None and command["value"] == 0:
                return "ZERO_DRIVE"
            return "UNBOUNDED"
    return "NOT_DEMONSTRATED"
