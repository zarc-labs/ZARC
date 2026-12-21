# SPDX-License-Identifier: Apache-2.0
"""Typed-output and timing equivalence comparison across admitted placements.

Compares execution records of one component source built in a standalone
controller, a local consolidated composition and a distributed placement.
The comparison is logical: physical execution, measured timing, state
transfer and link-loss behaviour remain outside this module and no
acceptance or deployment authority is granted here.
"""
import re

EXECUTION_SCHEMA = "zarc.placement-execution/1"
TOLERANCE_SCHEMA = "zarc.placement-tolerance/1"
EQUIVALENCE_SCHEMA = "zarc.placement-equivalence/1"
MAX_OUTPUTS = 256


class EquivalenceError(ValueError):
    """Invalid equivalence record, tolerance or comparison input."""


def _pin(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value) is not None


def _number(value):
    return type(value) in (int, float) and not isinstance(value, bool)


def _execution(record):
    if not isinstance(record, dict) or set(record) != {
            "schema", "component", "source_sha256", "placement", "outputs", "timing_ms"}:
        raise EquivalenceError("INVALID_RECORD")
    if record["schema"] != EXECUTION_SCHEMA:
        raise EquivalenceError("INVALID_RECORD")
    if not _identifier(record["component"]) or not _identifier(record["placement"]):
        raise EquivalenceError("INVALID_RECORD")
    if not _pin(record["source_sha256"]):
        raise EquivalenceError("INVALID_RECORD")
    outputs = record["outputs"]
    if not isinstance(outputs, list) or not 1 <= len(outputs) <= MAX_OUTPUTS \
            or not all(_number(value) for value in outputs):
        raise EquivalenceError("INVALID_RECORD")
    if not _number(record["timing_ms"]) or record["timing_ms"] < 0:
        raise EquivalenceError("INVALID_RECORD")
    return record


def _tolerance(value):
    if not isinstance(value, dict) or set(value) != {"schema", "output_epsilon", "timing_epsilon_ms"}:
        raise EquivalenceError("INVALID_RECORD")
    if value["schema"] != TOLERANCE_SCHEMA:
        raise EquivalenceError("INVALID_RECORD")
    if not _number(value["output_epsilon"]) or value["output_epsilon"] < 0 \
            or not _number(value["timing_epsilon_ms"]) or value["timing_epsilon_ms"] < 0:
        raise EquivalenceError("INVALID_RECORD")
    return value


def compare_placement_executions(reference, candidate, *, admitted_placements, tolerance):
    """Compare one component source across two placements within tolerances.

    A move is EQUIVALENT only when the domain algorithm source digest is
    unchanged, the candidate placement is admitted, typed outputs agree
    within the declared epsilon and timing stays within the declared bound.
    Any divergence is reported, never rounded into equivalence.
    """
    reference = _execution(reference)
    candidate = _execution(candidate)
    tolerance = _tolerance(tolerance)
    if not isinstance(admitted_placements, (list, tuple)) \
            or not all(_identifier(item) for item in admitted_placements):
        raise EquivalenceError("INVALID_RECORD")
    result = {"schema": EQUIVALENCE_SCHEMA, "decision": "EQUIVALENT",
              "component": reference["component"],
              "source_sha256": reference["source_sha256"],
              "placements": {"reference": reference["placement"], "candidate": candidate["placement"]},
              "output_comparison": None, "timing_comparison": None,
              "execution_authority": False, "acceptance": "NOT RUN"}
    if reference["component"] != candidate["component"]:
        result["decision"] = "COMPONENT_MISMATCH"
        return result
    if reference["source_sha256"] != candidate["source_sha256"]:
        # The domain algorithm source must not be edited for relocation.
        result["decision"] = "SOURCE_EDIT"
        return result
    if candidate["placement"] not in admitted_placements:
        result["decision"] = "PLACEMENT_INCOMPATIBLE"
        return result
    if len(reference["outputs"]) != len(candidate["outputs"]):
        result["decision"] = "OUTPUT_DIVERGENCE"
        return result
    delta = max(abs(a - b) for a, b in zip(reference["outputs"], candidate["outputs"]))
    result["output_comparison"] = {"max_abs_delta": delta, "epsilon": tolerance["output_epsilon"]}
    if delta > tolerance["output_epsilon"]:
        result["decision"] = "OUTPUT_DIVERGENCE"
        return result
    timing_delta = abs(reference["timing_ms"] - candidate["timing_ms"])
    result["timing_comparison"] = {"delta_ms": timing_delta, "epsilon_ms": tolerance["timing_epsilon_ms"]}
    if timing_delta > tolerance["timing_epsilon_ms"]:
        result["decision"] = "TIMING_EXCEEDED"
    return result
