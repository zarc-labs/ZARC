# SPDX-License-Identifier: Apache-2.0
"""Compare supplied logical and instrument observations against pinned tolerances."""
import re

from engineering.local_exchange.serialization import sha256_object

MAX_SAMPLES = 4096
PIN = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _match(value, pattern):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _integer(value, low=0, high=10**15):
    return type(value) is int and low <= value <= high


def compare_observations(plan, virtual, reference, *, expected_plan_sha256,
                         expected_virtual_sha256, expected_reference_sha256):
    """Compare exact or integer-scaled values, conservatively including uncertainty.

    Inputs are declarations backed by external pins. This is not instrument
    acquisition, authentication of a physical run, or independent acceptance.
    """
    for record, pin in ((plan, expected_plan_sha256), (virtual, expected_virtual_sha256),
                        (reference, expected_reference_sha256)):
        _require(isinstance(record, dict) and _match(pin, PIN) and sha256_object(record) == pin,
                 "record identity mismatch")
    _require(set(plan) == {"schema", "scenario", "source_commit", "stimulus_sha256",
                           "oracle_sha256", "review_sha256", "observables"}
             and plan["schema"] == "zarc.correlation-plan/1"
             and _match(plan["scenario"], NAME) and _match(plan["source_commit"], COMMIT)
             and all(_match(plan[key], PIN) for key in ("stimulus_sha256", "oracle_sha256", "review_sha256")),
             "invalid plan identity")
    definitions = plan["observables"]
    _require(isinstance(definitions, dict) and 1 <= len(definitions) <= 128,
             "invalid observable inventory")
    for identity, spec in definitions.items():
        _require(_match(identity, NAME) and isinstance(spec, dict)
                 and set(spec) == {"kind", "unit", "tolerance", "sample_count"}
                 and spec["kind"] in ("exact", "integer")
                 and _match(spec["unit"], NAME) and _integer(spec["tolerance"])
                 and _integer(spec["sample_count"], 1, MAX_SAMPLES)
                 and (spec["kind"] != "exact" or spec["tolerance"] == 0),
                 "invalid observable definition")
    _require(sum(spec["sample_count"] for spec in definitions.values()) <= MAX_SAMPLES,
             "sample budget exceeded")

    def observations(record, environment):
        _require(set(record) == {"schema", "environment", "provider", "source_commit", "scenario",
                                 "stimulus_sha256", "oracle_sha256", "configuration_sha256",
                                 "artifact_sha256", "instrument_sha256", "calibration_sha256", "samples"}
                 and record["schema"] == "zarc.correlation-observations/1"
                 and record["environment"] == environment and _match(record["provider"], NAME)
                 and all(record[key] == plan[key] for key in
                         ("scenario", "source_commit", "stimulus_sha256", "oracle_sha256"))
                 and all(_match(record[key], PIN) for key in ("configuration_sha256", "artifact_sha256")),
                 "unmatched observation scope")
        if environment == "PHYSICAL":
            _require(_match(record["instrument_sha256"], PIN) and _match(record["calibration_sha256"], PIN),
                     "physical instrument/calibration references required")
        else:
            _require(record["instrument_sha256"] is None and record["calibration_sha256"] is None,
                     "virtual observation must not claim physical instrumentation")
        samples = record["samples"]
        _require(isinstance(samples, list) and len(samples) <= MAX_SAMPLES, "invalid sample inventory")
        result = {}
        for sample in samples:
            _require(isinstance(sample, dict) and set(sample) ==
                     {"observable", "sequence", "value", "uncertainty", "quality"},
                     "invalid sample fields")
            observable = sample["observable"]
            _require(isinstance(observable, str) and observable in definitions, "unknown observable")
            spec = definitions[observable]
            sequence = sample["sequence"]
            _require(_integer(sequence, 0, spec["sample_count"] - 1), "invalid sample sequence")
            key = (observable, sequence)
            _require(key not in result, "duplicate sample")
            quality, value, uncertainty = sample["quality"], sample["value"], sample["uncertainty"]
            _require(quality in ("VALID", "UNAVAILABLE"), "invalid quality")
            if quality == "UNAVAILABLE":
                _require(value is None and uncertainty is None, "unavailable sample contains a value")
            elif spec["kind"] == "integer":
                _require(_integer(value, -10**15) and _integer(uncertainty), "invalid integer measurement")
            else:
                _require((type(value) in (bool, int, str))
                         and (type(value) is not str or 1 <= len(value) <= 128)
                         and (type(value) is not int or _integer(value, -10**15))
                         and type(uncertainty) is int and uncertainty == 0,
                         "invalid exact observation")
            result[key] = sample
        return result

    left = observations(virtual, "SIL")
    _require(reference.get("environment") in ("SIL", "PHYSICAL"), "unsupported comparison environment")
    right = observations(reference, reference["environment"])
    _require(virtual["provider"] != reference["provider"], "distinct declared providers required")
    rows = []
    for identity, spec in sorted(definitions.items()):
        for sequence in range(spec["sample_count"]):
            a, b = left.get((identity, sequence)), right.get((identity, sequence))
            row = {"observable": identity, "sequence": sequence, "unit": spec["unit"],
                   "tolerance": spec["tolerance"], "virtual": a, "reference": b}
            if a is None or b is None or a["quality"] != "VALID" or b["quality"] != "VALID":
                row.update(result="UNAVAILABLE", difference=None, worst_case_difference=None)
            elif spec["kind"] == "exact":
                same = type(a["value"]) is type(b["value"]) and a["value"] == b["value"]
                row.update(result="MATCH" if same else "MISMATCH", difference=None, worst_case_difference=None)
            else:
                difference = abs(a["value"] - b["value"])
                uncertainty = a["uncertainty"] + b["uncertainty"]
                worst = difference + uncertainty
                # A definite failure exceeds tolerance even at the favorable uncertainty bound.
                result = ("MATCH" if worst <= spec["tolerance"] else
                          "MISMATCH" if max(0, difference - uncertainty) > spec["tolerance"] else "INCONCLUSIVE")
                row.update(result=result, difference=difference, worst_case_difference=worst)
            rows.append(row)
    counts = {state: sum(row["result"] == state for row in rows)
              for state in ("MATCH", "MISMATCH", "INCONCLUSIVE", "UNAVAILABLE")}
    report = {"schema": "zarc.observation-correlation/1", "plan_sha256": expected_plan_sha256,
              "virtual_sha256": expected_virtual_sha256, "reference_sha256": expected_reference_sha256,
              "reference_environment": reference["environment"], "counts": counts, "rows": rows,
              "comparison_result": "HOLD" if any(counts[s] for s in counts if s != "MATCH") else "MATCH",
              "physical_provenance": "NOT VERIFIED", "independent_review": "NOT RUN",
              "acceptance": "NOT RUN"}
    return {**report, "report_sha256": sha256_object(report)}
