# SPDX-License-Identifier: Apache-2.0
"""Read-only reconciliation of separately sourced configuration identity stages."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from engineering.local_exchange.serialization import sha256_object
from engineering.services.composition import is_valid_identifier
from engineering.services.deployment import valid_digest

STAGES = ("intended", "configured", "built", "deployed", "observed")
IMAGE_STAGES = STAGES[2:]
MAX_CONTROLLERS = 128
MAX_COMPONENTS = 256
MAX_TIME = 2**63 - 1
MAX_BYTES = 16 * 1024 * 1024


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _fields(value, keys):
    return isinstance(value, dict) and set(value) == set(keys)


def _time(value):
    return type(value) is int and 0 <= value <= MAX_TIME


def _components(value, *, optional):
    if optional and value is None:
        return
    _require(isinstance(value, dict) and len(value) <= MAX_COMPONENTS,
             "invalid component inventory")
    for key, digest in value.items():
        _require(is_valid_identifier(key) and
                 (valid_digest(digest) or (optional and digest is None)),
                 "invalid component identity")


def _identity(row, stage, *, optional):
    _require(valid_digest(row["configuration_sha256"]) or
             (optional and row["configuration_sha256"] is None),
             "invalid configuration identity")
    image = row["image_sha256"]
    if stage in IMAGE_STAGES:
        _require(valid_digest(image) or (optional and image is None),
                 "invalid image identity")
    else:
        _require(image is None, "image is not applicable before build")
    _components(row["components"], optional=optional)


def reconcile_identities(plan, evidence, *, expected_plan_sha256,
                         expected_evidence_sha256, as_of_ms):
    """Compare every allocated stage without merging observations or authorizing updates.

    Times are externally normalized UTC epoch milliseconds, with declared
    uncertainty. This function does not authenticate sources or clocks.
    """
    _require(_time(as_of_ms), "invalid review time")
    _require(_fields(plan, ("schema", "configuration", "controllers")) and
             plan["schema"] == "zarc.configuration-identity-plan/1" and
             is_valid_identifier(plan["configuration"]), "invalid identity plan")
    _require(_fields(evidence, ("schema", "configuration", "plan_sha256", "records")) and
             evidence["schema"] == "zarc.configuration-identity-evidence/1" and
             evidence["configuration"] == plan["configuration"], "invalid evidence inventory")
    _require(valid_digest(expected_plan_sha256) and valid_digest(expected_evidence_sha256) and
             evidence["plan_sha256"] == expected_plan_sha256, "invalid external pins")
    controllers = plan["controllers"]
    records = evidence["records"]
    _require(isinstance(controllers, list) and 1 <= len(controllers) <= MAX_CONTROLLERS and
             isinstance(records, list) and len(records) <= MAX_CONTROLLERS * len(STAGES),
             "invalid controller or evidence inventory size")
    expected = {}
    for controller in controllers:
        _require(_fields(controller, ("id", "stages")) and
                 is_valid_identifier(controller["id"]) and controller["id"] not in expected and
                 _fields(controller["stages"], STAGES), "invalid or duplicate controller plan")
        expected[controller["id"]] = controller["stages"]
        for stage, row in controller["stages"].items():
            _require(_fields(row, ("origin", "organization", "scope", "max_age_ms",
                                   "configuration_sha256", "image_sha256", "components")) and
                     all(is_valid_identifier(row[k]) for k in ("origin", "organization", "scope")) and
                     _time(row["max_age_ms"]) and row["max_age_ms"] > 0,
                     "invalid stage allocation")
            _identity(row, stage, optional=False)
    supplied = {}
    for row in records:
        _require(_fields(row, ("controller", "stage", "origin", "organization", "scope",
                              "captured_ms", "uncertainty_ms", "quality",
                              "configuration_sha256", "image_sha256", "components")) and
                 all(is_valid_identifier(row[k]) for k in ("controller", "origin", "organization", "scope")) and
                 row["stage"] in STAGES and row["quality"] in ("VALID", "INVALID", "UNAVAILABLE") and
                 _time(row["captured_ms"]) and _time(row["uncertainty_ms"]),
                 "invalid observation record")
        _identity(row, row["stage"], optional=True)
        if row["quality"] != "VALID":
            _require(all(row[k] is None for k in ("configuration_sha256", "image_sha256", "components")),
                     "invalid or unavailable observation carries trusted values")
        key = (row["controller"], row["stage"])
        _require(key not in supplied, "duplicate stage observation")
        supplied[key] = row
    _require(sha256_object(plan) == expected_plan_sha256 and
             sha256_object(evidence) == expected_evidence_sha256, "identity record digest mismatch")

    findings, results = [], []
    def add(cid, stage, code, field=None):
        findings.append(dict(controller=cid, stage=stage, code=code, field=field))

    for cid, stages in sorted(expected.items()):
        if not any((cid, stage) in supplied for stage in STAGES):
            add(cid, None, "MISSING_CONTROLLER")
        for stage in STAGES:
            allocation = stages[stage]
            observation = supplied.get((cid, stage))
            start = len(findings)
            if observation is None:
                add(cid, stage, "MISSING_STAGE")
            else:
                for key in ("origin", "organization", "scope"):
                    if observation[key] != allocation[key]:
                        add(cid, stage, "SOURCE_MISMATCH", key)
                low = observation["captured_ms"] - observation["uncertainty_ms"]
                high = observation["captured_ms"] + observation["uncertainty_ms"]
                if low < 0 or high > as_of_ms:
                    add(cid, stage, "TIME_UNCERTAIN_OR_FUTURE")
                elif as_of_ms - low > allocation["max_age_ms"]:
                    add(cid, stage, "STALE")
                if observation["quality"] != "VALID":
                    add(cid, stage, "OBSERVATION_" + observation["quality"])
                else:
                    for field in ("configuration_sha256", "image_sha256"):
                        want, actual = allocation[field], observation[field]
                        if want is not None and actual is None:
                            add(cid, stage, "INACCESSIBLE", field)
                        elif want != actual:
                            add(cid, stage, "IDENTITY_MISMATCH", field)
                    actual_components = observation["components"]
                    if actual_components is None:
                        add(cid, stage, "INACCESSIBLE", "components")
                    else:
                        for component, digest in sorted(allocation["components"].items()):
                            if component not in actual_components:
                                add(cid, stage, "MISSING_COMPONENT", component)
                            elif actual_components[component] is None:
                                add(cid, stage, "INACCESSIBLE_COMPONENT", component)
                            elif actual_components[component] != digest:
                                add(cid, stage, "COMPONENT_MISMATCH", component)
                        for component in sorted(set(actual_components) - set(allocation["components"])):
                            add(cid, stage, "UNEXPECTED_COMPONENT", component)
            results.append(dict(controller=cid, stage=stage, expected=deepcopy(allocation),
                                observation=deepcopy(observation),
                                result="MATCH" if len(findings) == start else "HOLD"))
    for (cid, stage), row in sorted(supplied.items()):
        if cid not in expected:
            add(cid, stage, "UNEXPECTED_CONTROLLER")
            results.append(dict(controller=cid, stage=stage, expected=None,
                                observation=deepcopy(row), result="HOLD"))
    report = dict(schema="zarc.configuration-identity-report/1",
                  configuration=plan["configuration"], plan_sha256=expected_plan_sha256,
                  evidence_sha256=expected_evidence_sha256, as_of_ms=as_of_ms,
                  stages=results, findings=findings, result="HOLD" if findings else "MATCH",
                  source_authentication="NOT RUN", clock_calibration="NOT RUN",
                  deployment_authority=False, acceptance="NOT RUN")
    report["report_sha256"] = sha256_object(report)
    return report


def _read_record(path):
    def pairs(items):
        result = {}
        for key, value in items:
            _require(key not in result, "duplicate JSON key")
            result[key] = value
        return result
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    _require(0 < len(raw) <= MAX_BYTES, "invalid local record size")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--evidence-sha256", required=True)
    parser.add_argument("--as-of-ms", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    report = reconcile_identities(_read_record(args.plan), _read_record(args.evidence),
                                 expected_plan_sha256=args.plan_sha256,
                                 expected_evidence_sha256=args.evidence_sha256,
                                 as_of_ms=args.as_of_ms)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write("\n")
    return 0 if report["result"] == "MATCH" else 1


if __name__ == "__main__":
    raise SystemExit(main())
