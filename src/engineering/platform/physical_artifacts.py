# SPDX-License-Identifier: Apache-2.0
"""Reconcile actual physical campaign supporting artifact bytes and timing analysis."""
import hashlib
import json
import os
import stat
from .physical_records import digest, exact, identity, require
from .response_time_analysis import analyze

PLAN_ARTIFACTS = ("workload", "configuration", "response_time_analysis")
EVIDENCE_ITEMS = ("instrument_calibration", "linker_map", "separate_saturation_report")
MAX_ANALYSIS_BYTES = 2 * 1024 * 1024
MAX_SUPPORTING_BYTES = 2 * 1024 * 1024 * 1024


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def _identity_of_file(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _read_artifact(path, limit, retain=False):
    require(not path.is_symlink() and path.is_file(), "missing regular artifact")
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= limit, "invalid artifact size")
    sha = hashlib.sha256()
    count = 0
    data = bytearray() if retain else None
    with path.open("rb") as stream:
        require(_identity_of_file(os.fstat(stream.fileno())) == _identity_of_file(before),
                "artifact replaced before read")
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            count += len(chunk)
            require(count <= limit, "artifact exceeds size bound")
            sha.update(chunk)
            if retain:
                data.extend(chunk)
        require(_identity_of_file(os.fstat(stream.fileno())) == _identity_of_file(before),
                "artifact changed during read")
    require(not path.is_symlink() and _identity_of_file(path.lstat()) == _identity_of_file(before)
            and count == before.st_size, "artifact changed during verification")
    return sha.hexdigest(), bytes(data) if retain else None


def file_digest(path):
    return _read_artifact(path, MAX_SUPPORTING_BYTES)[0]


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
            actual, raw = _read_artifact(path, MAX_ANALYSIS_BYTES, retain=True)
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
