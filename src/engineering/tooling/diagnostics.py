# SPDX-License-Identifier: Apache-2.0
"""One machine-readable envelope for the result of a gate run [PRD-201].

Every catalogued command is a verdict a person or a workflow has to read. Before this
module each one invented its own surface: some printed prose, some printed a JSON
document of their own shape, and several refused only through a `SystemExit` string. An
anything that wants to collect gate results had to parse each command separately, and a
collected result carried no identity: not which revision was checked, not which run
produced it, not which reason the gate actually refused for.

This module defines the single record those commands emit. It is deliberately a contract
and not a logger: there is no `logging` configuration, no handler and no level, because a
gate result is evidence, not a diagnostic stream. `engineering.services.evidence.record`
already has a schema for the evidence a gate *cites*; this is the envelope for the run
itself.

The record, `zarc.gate-result/1`, is emitted as a JSON sidecar next to the gate's own
output (`--json-report PATH`) and always carries the same top-level keys:

    schema        the contract version, so a consumer can branch instead of guess
    gate          the catalogued command name, e.g. "oaif-vendor"
    run_id        a unique id for this run, stable for the life of the record
    command       the argv the gate was invoked with
    revision      the ZARC commit under review, or None when not resolvable
    started_at / finished_at
    verdict       PASS | FAIL | REFUSED | ERROR  (see VERDICTS)
    reason_codes  stable codes drawn from REASON_CODES; never free text
    detail        optional human-readable context; never the only carrier of a verdict
    record_sha256 the digest of the canonical record, computed before it is written

Rules a consumer may rely on, all enforced here rather than documented and hoped for:
`verdict` is one of four values, every `reason_code` is a declared code, a `PASS` never
carries a reason code, and a non-`PASS` always names at least one reason. A record that
breaks those rules raises instead of being written, so a gate cannot emit a result that
reads as green without being one.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import subprocess
import uuid
from pathlib import Path

from engineering.tooling import run_bounded

SCHEMA = "zarc.gate-result/1"
VERDICTS = ("PASS", "FAIL", "REFUSED", "ERROR")

# Stable codes. A gate maps its own refusal onto one of these; a code that is not declared
# here is a defect in the gate, not a free-text escape hatch.
REASON_CODES = {
    "PRECONDITION_REFUSED": "an argument or an input state the gate requires was absent",
    "RECORDS_NOT_RECORDED": "a required governance record is not present in the tree",
    "SIGNATURE_NOT_VERIFIED": "a detached signature did not verify against the recorded identity",
    "PIN_MISMATCH": "a committed pin and the measured upstream identity disagree",
    "CHECKOUT_UNREADABLE": "a pinned checkout or blob could not be read",
    "PROCESS_TIMEOUT": "an external process exceeded its bound and was abandoned",
    "UNEXPECTED_ERROR": "the run raised something the gate does not classify",
    "RECORD_CHANGED": "the tree or a record moved underneath the run",
}

REQUIRED = ("schema", "gate", "run_id", "command", "revision", "started_at",
            "finished_at", "verdict", "reason_codes", "detail", "record_sha256")


def now():
    """Second-resolution UTC stamp, the format every other governance record uses."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def revision(root=None):
    """The commit under review, or None. Bounded, because a stuck git is not a verdict."""
    try:
        completed = run_bounded(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                                check=False, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.decode("ascii", errors="replace").strip() or None


def canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(record):
    return hashlib.sha256(canonical({key: value for key, value in record.items()
                                     if key != "record_sha256"})).hexdigest()


def begin(gate, command, root=None, run_id=None):
    """Start a record. The revision is measured at the start, not at the end, so a run that
    changes the tree reports what it began against."""
    return {"schema": SCHEMA, "gate": gate, "run_id": run_id or uuid.uuid4().hex,
            "command": [str(part) for part in command], "revision": revision(root),
            "started_at": now(), "finished_at": None, "verdict": None,
            "reason_codes": [], "detail": None, "record_sha256": None}


def classify(error):
    """Map an exception onto a declared reason code. Never returns prose."""
    if isinstance(error, subprocess.TimeoutExpired):
        return "PROCESS_TIMEOUT"
    if isinstance(error, ValueError) and "pin" in str(error).lower():
        return "PIN_MISMATCH"
    if isinstance(error, (FileNotFoundError, NotADirectoryError, PermissionError, KeyError)):
        return "CHECKOUT_UNREADABLE"
    if isinstance(error, ValueError):
        return "PRECONDITION_REFUSED"
    return "UNEXPECTED_ERROR"


def finish(record, verdict, reason_codes=(), detail=None):
    """Close a record and seal it. Raises rather than writing an unsound verdict."""
    record["finished_at"] = now()
    record["verdict"] = verdict
    record["reason_codes"] = list(reason_codes)
    record["detail"] = None if detail is None else str(detail)[:2000]
    record["record_sha256"] = digest(record)
    problems = validate(record)
    if problems:
        raise ValueError("gate-result record violates its own contract: " + "; ".join(problems))
    return record


def validate(record):
    """Return the list of contract violations; empty means the record is well formed."""
    problems = []
    missing = [key for key in REQUIRED if key not in record]
    if missing:
        return ["missing keys: " + ", ".join(missing)]
    if record["schema"] != SCHEMA:
        problems.append(f"schema is {record['schema']!r}, expected {SCHEMA!r}")
    if record["verdict"] not in VERDICTS:
        problems.append(f"verdict {record['verdict']!r} is not one of {VERDICTS}")
    unknown = [code for code in record["reason_codes"] if code not in REASON_CODES]
    if unknown:
        problems.append("undeclared reason codes: " + ", ".join(unknown))
    if record["verdict"] == "PASS" and record["reason_codes"]:
        problems.append("a PASS record carries reason codes")
    if record["verdict"] in ("FAIL", "REFUSED", "ERROR") and not record["reason_codes"]:
        problems.append(f"a {record['verdict']} record names no reason code")
    if not record["run_id"] or not record["gate"]:
        problems.append("run_id and gate must be non-empty")
    if record["record_sha256"] != digest(record):
        problems.append("record_sha256 does not match the canonical record")
    return problems


def sidecar(output, gate):
    """The default location: alongside the gate's own output path, never inside it."""
    return Path(output).with_name(f"{Path(output).stem}.{gate}.gate-result.json")


def write(record, path):
    """Emit the sidecar once. A gate result is evidence, so an existing record is refused
    rather than silently overwritten; pass a new path to keep both runs."""
    problems = validate(record)
    if problems:
        raise ValueError("refusing to write an unsound gate-result record: "
                         + "; ".join(problems))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return path


__all__ = ["REASON_CODES", "REQUIRED", "SCHEMA", "VERDICTS", "begin", "canonical", "classify",
           "digest", "finish", "revision", "sidecar", "validate", "write"]
