# SPDX-License-Identifier: Apache-2.0
"""Reconcile actual physical campaign supporting artifact bytes and timing analysis."""
import hashlib
import json
from .physical_records import digest, exact, identity, require
from .response_time_analysis import analyze

PLAN_ARTIFACTS = ("workload", "configuration", "response_time_analysis")
EVIDENCE_ITEMS = ("instrument_calibration", "linker_map", "separate_saturation_report")
MAX_ANALYSIS_BYTES = 2 * 1024 * 1024


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def file_digest(path):
    require(not path.is_symlink() and path.is_file(), "missing regular artifact")
    sha = hashlib.sha256()
    count = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
            count += len(chunk)
    require(count > 0, "empty artifact")
    return sha.hexdigest()


def verify_supporting_items(plan, evidence_items, supporting_paths):
    """Match the actual bytes to approved plan and declared evidence digests.

    Paths are supplied by the trusted local operator; no paths from the
    evidence JSON are opened. The analyzer is executed again on the exact
    reviewed input, rather than accepting a claimed PASS in the artifact.
    This does not authenticate the evidence origin or approve the analysis.
    """
    exact(supporting_paths, PLAN_ARTIFACTS + EVIDENCE_ITEMS)
    verified = {}
    for name in PLAN_ARTIFACTS + EVIDENCE_ITEMS:
        expected = (plan if name in PLAN_ARTIFACTS else evidence_items)[name + "_sha256"]
        require(digest(expected), "invalid supporting item digest")
        if name == "response_time_analysis":
            path = supporting_paths[name]
            require(not path.is_symlink() and path.is_file()
                    and path.stat().st_size <= MAX_ANALYSIS_BYTES, "invalid analysis artifact")
            with path.open("rb") as stream:
                raw = stream.read(MAX_ANALYSIS_BYTES + 1)
            require(0 < len(raw) <= MAX_ANALYSIS_BYTES, "invalid analysis artifact size")
            actual = hashlib.sha256(raw).hexdigest()
        else:
            actual = file_digest(supporting_paths[name])
        require(actual == expected, "supporting artifact mismatch: " + name)
        verified[name] = actual
    analysis_input = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    exact(analysis_input, ("schema", "task_id", "tasks"))
    require(analysis_input["schema"] == "zarc.fixed-priority-response-input/1"
            and identity(analysis_input["task_id"]), "invalid analysis input")
    result = analyze(analysis_input["tasks"])
    target = next((task for task in analysis_input["tasks"]
                   if task["id"] == analysis_input["task_id"]), None)
    require(target is not None and target["deadline_ns"] == plan["deadline_ns"]
            and target["period_ns"] == plan["period_ns"]
            and target["jitter_ns"] >= plan["release_jitter_ns"],
            "analysis and campaign allocation mismatch")
    return {"artifacts": verified, "response_time_analysis": result,
            "acceptance": "NOT RUN"}
