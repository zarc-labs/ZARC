"""Scoped incident reproduction exports; never an authoritative recorder."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from .serialization import sha256_object

MAX_ITEMS = 4096
MAX_TICK = 2**63 - 1
LIMITATION = "Engineering reproduction export; not the authoritative recorder or evidence of physical execution."


def _identifier(value):
    return isinstance(value, str) and 0 < len(value) <= 80 and all(
        c.isascii() and (c.isalnum() or c in "-_.") for c in value
    )


def _digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _require(condition, field):
    if not condition:
        raise ValueError(f"incident reproduction: invalid {field}")


def _fields(value, keys, field):
    _require(isinstance(value, dict) and set(value) == set(keys), field)


def _text(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 1024 and len(value) <= 1024


def _tick(value):
    return type(value) is int and 0 <= value <= MAX_TICK


def _identifiers(values):
    return (isinstance(values, list) and 0 < len(values) <= MAX_ITEMS
            and all(_identifier(v) for v in values) and len(values) == len(set(values)))


def _model(model):
    _fields(model, ("id", "version", "sha256", "limitations"), "model")
    _require(_identifier(model["id"]) and _identifier(model["version"])
             and _digest(model["sha256"]), "model identity")
    limitations = model["limitations"]
    _require(isinstance(limitations, list) and 0 < len(limitations) <= 64
             and all(_text(v) for v in limitations), "model limitations")


def build_reproduction(record, authorization, *, authorized_policy_sha256):
    """Build from a pinned, caller-authorized disclosure policy.

    Only explicitly selected scalar stimuli are exported. The caller must
    establish lawful authorization and trusted policy pin outside this function.
    Unsupported observations, e.g. images, are never copied. Time is relative
    to the first approved observed stimulus, not the recorder's absolute time.
    """
    _fields(record, ("schema", "incident_id", "recorder", "clock", "observations"), "record")
    _require(record["schema"] == "zarc.incident-observations/1"
             and _identifier(record["incident_id"]), "record identity")
    recorder = record["recorder"]
    _fields(recorder, ("id", "version", "record_ref", "record_sha256"), "recorder")
    _require(all(_identifier(recorder[k]) for k in ("id", "version", "record_ref"))
             and _digest(recorder["record_sha256"]), "recorder identity")
    clock = record["clock"]
    _fields(clock, ("id", "ticks_per_second"), "clock")
    _require(_identifier(clock["id"]) and type(clock["ticks_per_second"]) is int
             and 0 < clock["ticks_per_second"] <= MAX_TICK, "clock identity/scale")
    _fields(authorization, ("schema", "id", "purpose", "record_sha256",
                            "approved_stimuli", "model"), "authorization")
    _require(authorization["schema"] == "zarc.incident-disclosure/1"
             and _identifier(authorization["id"]) and _identifier(authorization["purpose"]),
             "authorization identity")
    _require(_digest(authorized_policy_sha256)
             and sha256_object(authorization) == authorized_policy_sha256, "trusted policy pin")
    _require(authorization["record_sha256"] == sha256_object(record), "source record pin")
    approved = authorization["approved_stimuli"]
    _require(_identifiers(approved), "approved stimulus inventory")
    _model(authorization["model"])
    observations = record["observations"]
    _require(isinstance(observations, list) and len(observations) <= MAX_ITEMS, "observation inventory")
    seen, selected = set(), []
    last = -1
    for obs in observations:
        _require(isinstance(obs, dict) and _identifier(obs.get("id")), "observation identity")
        sid = obs["id"]
        _require(sid not in seen, "duplicate observation")
        seen.add(sid)
        if sid not in approved:
            continue
        _fields(obs, ("id", "tick", "valid", "value"), "selected observation")
        _require(_tick(obs["tick"]) and obs["tick"] >= last and type(obs["valid"]) is bool,
                 "selected observation time/validity")
        value = obs["value"]
        _require((obs["valid"] and (type(value) is bool or
                 (type(value) is int and -2**31 <= value < 2**31)))
                 or (not obs["valid"] and value is None), "selected scalar or invalid stimulus")
        last = obs["tick"]
        selected.append(obs)
    first = selected[0]["tick"] if selected else 0
    body = {
        "schema": "zarc.incident-reproduction/1",
        "incident_id": record["incident_id"],
        "authoritative_recorder": deepcopy(recorder),
        "source_sha256": authorization["record_sha256"],
        "authorization_id": authorization["id"],
        "authorization_sha256": authorized_policy_sha256,
        "purpose": authorization["purpose"],
        "model": deepcopy(authorization["model"]),
        "stimuli": [{"id": o["id"], "relative_tick": o["tick"] - first,
                     "valid": o["valid"], "value": o["value"]} for o in selected],
        "missing_stimuli": sorted(set(approved) - seen),
        "redacted_count": len(observations) - len(selected),
        "time_basis": {"kind": "relative-to-first-approved-observation",
                       "clock_id": clock["id"], "ticks_per_second": clock["ticks_per_second"]},
        "limitations": [LIMITATION, "No independent recipient or recorder compliance claim."],
        "acceptance": "NOT RUN",
    }
    return {"body": body, "sha256": sha256_object(body)}


def _replay_binding(replay, expected_package_sha256, body):
    """Bind a supplied synthetic replay report to this exact reproduction export.

    The binding is by digest and stimulus identity only. Whoever executed the
    replay is not authenticated here; the report stays an observation.
    """
    from .observation_replay import SCENARIO as REPLAY_SCHEMA
    _fields(replay, ("body", "sha256"), "replay")
    _require(_digest(replay["sha256"])
             and sha256_object(replay["body"]) == replay["sha256"], "replay digest")
    report = replay["body"]
    _require(isinstance(report, dict) and report.get("schema") == REPLAY_SCHEMA
             and report.get("acceptance") == "NOT RUN", "replay identity")
    _require(report.get("reproduction_sha256") == expected_package_sha256,
             "replay does not bind to the linked reproduction export")
    outputs = report.get("outputs")
    stimuli = body["stimuli"]
    _require(isinstance(outputs, list) and len(outputs) == len(stimuli)
             and [row.get("id") for row in outputs] == [s["id"] for s in stimuli]
             and [row.get("generation") for row in outputs] == list(range(len(stimuli))),
             "replay outputs do not cover the exported stimuli exactly")
    return report


def link_regression(package, disposition, *, expected_package_sha256, replay=None):
    """Link an exact reproduction export to a versioned scenario or an open reason.

    A test verdict is retained as a supplied observation, not product acceptance.
    The caller must separately authenticate test execution and scenario bytes.
    A supplied synthetic replay report is digest-bound to this exact export and
    its stimulus inventory; replay execution itself is never authenticated here.
    """
    _fields(package, ("body", "sha256"), "package")
    _require(_digest(expected_package_sha256) and package["sha256"] == expected_package_sha256
             and sha256_object(package["body"]) == expected_package_sha256, "package pin")
    body = package["body"]
    _require(isinstance(body, dict) and body.get("schema") == "zarc.incident-reproduction/1"
             and _identifier(body.get("incident_id")) and body.get("acceptance") == "NOT RUN"
             and isinstance(body.get("missing_stimuli"), list)
             and isinstance(body.get("stimuli"), list), "package identity")
    _require(isinstance(disposition, dict), "regression disposition")
    status = disposition.get("status")
    if status == "LINKED":
        _fields(disposition, ("status", "scenario_id", "scenario_version", "scenario_sha256",
                              "source_commit", "fixture_sha256", "verdict"), "scenario")
        _require(not body["missing_stimuli"] and bool(body["stimuli"]), "missing reproduction stimulus")
        _require(all(_identifier(disposition[k]) for k in ("scenario_id", "scenario_version"))
                 and all(_digest(disposition[k]) for k in ("scenario_sha256", "fixture_sha256")),
                 "scenario identity")
        commit = disposition["source_commit"]
        _require(isinstance(commit, str) and len(commit) == 40
                 and all(c in "0123456789abcdef" for c in commit), "source commit")
        _require(disposition["verdict"] in ("PASS", "FAIL", "NOT RUN", "INCONCLUSIVE"),
                 "scenario verdict")
    elif status == "UNRESOLVED":
        _fields(disposition, ("status", "reason", "owner"), "unresolved reproduction")
        _require(_text(disposition["reason"]) and _identifier(disposition["owner"]), "open reason/owner")
    else:
        raise ValueError("incident reproduction: invalid regression status")
    result = {
        "schema": "zarc.incident-regression-link/1",
        "incident_id": body["incident_id"],
        "reproduction_sha256": expected_package_sha256,
        "disposition": deepcopy(disposition),
        "evidence_class": "ENGINEERING_REFERENCE",
        "acceptance": "NOT RUN",
        "limitations": [LIMITATION, "Supplied scenario verdict is not independently verified."],
    }
    if replay is not None:
        report = _replay_binding(replay, expected_package_sha256, body)
        result["replay_sha256"] = replay["sha256"]
        result["replay_binding"] = "DIGEST_BOUND"
        result["replay_scope"] = report.get("scope")
        result["limitations"].append(
            "Replay report is digest-bound to this export; its execution is not authenticated.")
    return {"body": result, "sha256": sha256_object(result)}
