# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Susmith Manalil Radhakrishnan and ZARC contributors
"""Verify the 5.0.0 requirements snapshot and its rendered publications."""

import argparse
import base64
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIR = Path("docs/requirements/5.0.0")
BASELINE = "requirements-v5.0.0-terminology-draft.1"
LEGACY_COMMITS = {
    "requirements-v1.0.0": "f0ba658a7eab25bd46f705deddf9e4dcb538dbbd",
    "requirements-v1.1.0": "c0bd2c392af986df052a8f0bfbf2a965702c7801",
}
# Each historical baseline is addressed by commit and tree instead of by a tag
# name: the pre-1.0.0 tag namespace was retired, and a pinned tree states a
# stronger immutability claim than a ref that a later push could repoint.
LEGACY_TREES = {
    "requirements-v1.0.0": "d36acbef7b9219ef9f9b7716fc5a05934fe95db3",
    "requirements-v1.1.0": "a85569b30bdbfdc58c72bdb6585173772911cd68",
}
OLD_REGISTER = "docs/architecture/12-Requirements-Verification.csv"
REQ_ID = r"ZARC-[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-[0-9]+"
CLAUSE_ID = rf"{REQ_ID}\.[1-9][0-9]*"
NAMESPACE = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
COLUMNS = {
    "requirements.csv": ("ID", "Parent", "Scope", "Gate", "Owner", "Profile",
                         "Applicability", "Claim_scope", "Requirement", "Acceptance",
                         "Verification_method", "Stakeholder_needs", "Status", "Evidence"),
    "clauses.csv": ("Clause_ID", "Parent_ID", "Scope", "Requirement", "Acceptance"),
    "needs.csv": ("ID", "Need"),
    "vocabulary.csv": ("Condition", "Meaning", "Kind"),
    "trace.csv": ("Requirement_ID", "Verification_ID", "Method", "Evidence"),
    "mapping-1.0.0-to-5.0.0.csv": (
        "Old_ID", "Primary_ID", "Successor_IDs", "Disposition",
        "Statement", "Acceptance", "Review", "Rationale",
    ),
}
ARTIFACTS = {"software-requirements.docx", "software-requirements.pdf"}
FILES = {*COLUMNS, *ARTIFACTS, "README.md"}
SCOPE = "Requirements-only terminology revision; product acceptance NOT RUN."
# The citation this revision is required to carry. Issue #345 recorded the terminology
# work and was closed as completed on 2026-12-08, so it is provenance, not an active
# change request: no open CR authorizes this approval, and the approval is blocked on
# owner action. Naming it here keeps the manifest honest and keeps a closed issue from
# being read as live consent.
ACTIVE_CHANGE_REQUEST = 'NONE: no active change request authorizes this approval; issue #345 is closed as completed (2026-12-08T18:41:38Z); approval is blocked on owner action'
# The register amendment adopting ZARC-SEC-002 and ZARC-SAF-002 plus the
# SELECTED:SECURITY_MONITORING condition raises these census values from
# 380/111/131. A change here is a register amendment and must match manifest.json.
COUNTS = {
    "requirements": 382, "clauses": 46, "needs": 54,
    "activation_conditions": 112, "scope_qualifiers": 20, "trace_rows": 382,
    "historical_mapping_rows": 267,
}
VOCABULARY_ROWS = 132
SCOPES = {"H0", "H1", "D", "LAB", "P", "PORT", "R"}
GATES = {"H0", "H1", "D", "G0", "G1", "G2", "G3", "G4", "G5", "P", "R"}
OWNERS = {
    "AI Owner", "Developer Experience Owner", "Platform Owner", "Product Owner",
    "Program Owner", "Quality Owner", "Safety and Security Owner", "Safety Owner",
    "Security Owner", "Tooling Owner", "Verification Owner",
}
METHODS = {"Review", "Analysis", "Test", "Inspection", "Simulation", "HIL"}
# Profile is one controlled profile code, a slash-joined compound of distinct codes,
# or one controlled non-profile record label. Adopting another code or label requires
# an explicit edit here, in the register and in the service-side copy
# (src/engineering/services/configuration_applicability.py). A prose description of a
# review or a comma-joined compound is not a Profile; the SRS separates distinct
# selectable profiles with a slash only.
PROFILE_CODES = frozenset({
    "P-ACCEL", "P-AAOS", "P-AI", "P-BROKER", "P-CALIBRATION", "P-COMPANION",
    "P-DATA", "P-DIAG", "P-FLEET", "P-HPC", "P-INDUSTRIAL", "P-INTEROP",
    "P-LEGACY", "P-MIGRATION", "P-PLATFORM", "P-POWER", "P-PROVIDER", "P-SAFETY",
    "P-SDV", "P-SECURITY", "P-SMP", "P-TOOLING", "P-UPDATE", "P-VIRTUAL",
    "P-ZBUS", "P-ZONAL",
})
RECORD_PROFILES = frozenset({
    "Core", "Engineering handoff", "Public specification",
    "Standard governance and interoperability",
})
PROGRAMME_PROFILES = frozenset(
    f"Programme / {area}" for area in
    ("Adoption", "Economics", "Governance", "Manufacturing", "Supplier"))
# One controlled criterion states a complete condition rather than a method list.
# It is a recorded value, so adopting another sentence requires an explicit edit here.
METHOD_SENTENCES = {
    "Independent review and test when the acceptance criterion specifies a fixture",
}
MAPPING_DISPOSITIONS = {"RETAINED_ID", "REALLOCATED", "CONSOLIDATED"}
# The mapping schema carries no reviewer identity or date, so any state other than
# pending would be unsubstantiated by the record itself.
MAPPING_REVIEW_STATES = {"PENDING"}
# The namespace `ssh-keygen -Y verify -n` must be told to accept, and the only
# trust root admitted for it is the per-revision anchor named by BASELINE.
APPROVAL_NAMESPACE = "zarc-requirements-approval"
SIGNER_KEY_TYPES = {"ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256",
                    "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp512"}
SIGNER_PRINCIPAL = r"[A-Za-z0-9@._-]+"
# The flags and options OpenSSH admits before the key type (ssh-keygen(1)). An
# unrecognised token there is a malformed anchor, not a comment to be ignored:
# silently skipping it would let a line be read as a different principal.
SIGNER_FLAGS = {"*", "cert-time", "no-port-forwarding", "no-X11-forwarding",
                "no-agent-forwarding", "no-pty", "interactive"}
SIGNER_OPTIONS = {"namespaces", "from", "valid-principals", "valid-authorizers"}
# The approval record is a two-state record, and each state has its own evidence
# requirement. PENDING must claim nothing it cannot show; APPROVED must carry a
# signer, a real UTC instant, the scope actually approved and a signature that
# passes this revision's own anchor. Any other value is not a state at all.
APPROVAL_STATES = {"PENDING", "APPROVED"}
PENDING_EVIDENCE = ("signer", "approved_at", "selected_scope")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def controlled_method(value):
    """A verification method names controlled methods, not free prose."""
    if value in METHOD_SENTENCES:
        return True
    return all(part in METHODS for part in re.split(r",\s*|\s+and\s+", value))


def controlled_profile(value):
    """True only for a controlled Profile record: label, code or distinct-code compound."""
    if not isinstance(value, str) or not value:
        return False
    if value in RECORD_PROFILES or value in PROGRAMME_PROFILES:
        return True
    parts = value.split(" / ")
    return all(part in PROFILE_CODES for part in parts) and len(set(parts)) == len(parts)


def default_signers_path():
    """The authorization file a revision must establish for itself.

    Location: `.github/allowed-signers/<BASELINE>`, i.e. one trust anchor per
    baseline revision, named by the exact value of `BASELINE`. The name is the
    whole point: a key admitted for an earlier revision authorizes that revision
    and nothing else, so `.github/allowed-signers/requirements-v5.0.0` is not an
    anchor for `requirements-v5.0.0-terminology-draft.1`. The file format and the
    admission route are documented in `.github/allowed-signers/README.md`. A
    missing file is not a skipped check either; see `anchor_state`.
    """
    return ROOT / ".github/allowed-signers" / BASELINE


def display(path):
    """Repository-relative form for messages, falling back to the given path."""
    path = Path(path)
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def parse_allowed_signers(path):
    """Read a trust anchor; return ({principal: [(key type, base64 key)]}, problems).

    Grammar is the OpenSSH `allowed_signers` one (ssh-keygen(1),
    AUTHSIGNATURES): `principal [flags] [options] key-type base64-key [comment]`,
    one admitted key per line. An entry is admitted only when the principal is
    well-formed, the key type is one of `SIGNER_KEY_TYPES`, the key material
    decodes from base64 to at least 32 bytes, and the entry binds
    `namespaces="zarc-requirements-approval"`. An entry that omits or misspells
    that namespace binds nothing for this purpose, so it is a defect rather than
    an admitted key. Blank lines and `#` comments are documentation, never an
    admitted key, which is what lets the anchor exist before any key is admitted.
    """
    admitted, problems = {}, []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line, where = line.strip(), f"{display(path)}:{number}"
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        principal = fields[0]
        position = next((index for index, field in enumerate(fields[1:], 1)
                         if field in SIGNER_KEY_TYPES), None)
        if position is None or position + 1 >= len(fields):
            problems.append(f"{where}: no recognised key type and key material")
            continue
        unexpected = [field for field in fields[1:position]
                      if field not in SIGNER_FLAGS
                      and (field.split("=", 1)[0] not in SIGNER_OPTIONS or "=" not in field)]
        if unexpected:
            problems.append(f"{where}: unrecognised flag or option {unexpected[0]!r} before the key")
            continue
        if not re.fullmatch(SIGNER_PRINCIPAL, principal):
            problems.append(f"{where}: principal {principal!r} is outside the controlled form")
            continue
        key = fields[position + 1]
        try:
            material = base64.b64decode(key, validate=True)
        except ValueError:
            problems.append(f"{where}: key material for {principal} is not base64")
            continue
        if len(material) < 32:
            problems.append(f"{where}: key material for {principal} is truncated")
            continue
        options = " ".join(fields[1:position])
        bound = re.search(r'\bnamespaces="([^"]*)"|\bnamespaces=(\S+)', options)
        namespaces = (bound.group(1) if bound.group(1) is not None else bound.group(2)) if bound else None
        if namespaces != APPROVAL_NAMESPACE:
            problems.append(f'{where}: entry for {principal} does not bind '
                            f'namespaces="{APPROVAL_NAMESPACE}" (found {namespaces!r})')
            continue
        admitted.setdefault(principal, []).append((fields[position], key))
    return admitted, problems


def anchor_state(path):
    """Classify the trust root a signature would be checked against.

    States: `NOT RUN` when no anchor was supplied or the file is absent or
    unreadable, `EMPTY` when the file exists but admits no key for the approval
    namespace, `PRESENT` when at least one key is admitted. `NOT RUN` is the
    honest report for a revision whose owner has not admitted a key yet: it
    neither passes nor silently skips the signature check, and no APPROVED claim
    can be established or refuted from the repository in that state.
    """
    if path is None:
        return {"state": "NOT RUN", "path": None, "principals": {}, "problems": [],
                "reason": "no allowed-signers anchor was supplied for this run"}
    path = Path(path)
    if not path.is_file():
        return {"state": "NOT RUN", "path": display(path), "principals": {}, "problems": [],
                "reason": f"no trust anchor file at {display(path)}; this revision "
                          f"has not admitted a signing key"}
    try:
        principals, problems = parse_allowed_signers(path)
    except (OSError, UnicodeError) as error:
        return {"state": "NOT RUN", "path": display(path), "principals": {},
                "problems": [f"{display(path)}: unreadable ({error})"],
                "reason": f"trust anchor at {display(path)} could not be read"}
    keys = sum(len(entries) for entries in principals.values())
    reason = (f"{keys} admitted key(s) for {len(principals)} principal(s) in namespace "
              f"{APPROVAL_NAMESPACE}" if keys else
              f"anchor at {display(path)} admits no key for namespace {APPROVAL_NAMESPACE}")
    return {"state": "PRESENT" if keys else "EMPTY", "path": display(path), "file": str(path),
            "principals": principals, "problems": problems, "reason": reason}


def verify_approval_signature(decision, signature, anchor):
    """Check a detached SSH signature against this revision's own anchor.

    Returns `(verdict, detail)` where verdict is `PASS`, `FAIL` or `NOT RUN`.
    Only a `PRESENT` anchor can produce a verdict at all, and only a zero exit
    from `ssh-keygen -Y verify` produces `PASS`; anything else refuses to
    conclude or refutes the claim. An anchor listing other principals does not
    vouch for the signer named by the decision.
    """
    if anchor["state"] != "PRESENT":
        return "NOT RUN", anchor["reason"]
    signer = decision["signer"]
    if signer not in anchor["principals"]:
        return "FAIL", (f"signer {signer!r} is not an admitted principal in {anchor['path']}"
                        f" (admitted: {', '.join(sorted(anchor['principals'])) or 'none'})")
    signed = canonical_decision(decision)
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "decision.sig"
        path.write_text(signature, encoding="utf-8")
        try:
            check = subprocess.run(
                ["ssh-keygen", "-Y", "verify", "-f", anchor["file"], "-I", signer,
                 "-n", APPROVAL_NAMESPACE, "-s", str(path)],
                input=signed, capture_output=True, timeout=60,
            )
        except subprocess.TimeoutExpired:
            raise ValueError("signature verification did not complete within 60 seconds") from None
    if check.returncode != 0:
        detail = check.stderr.decode(errors="replace").strip()
        return "FAIL", f"ssh-keygen -Y verify rejected the signature: {detail[:200]}"
    return "PASS", f"signature verifies for {signer!r} against {anchor['path']}"


def canonical_decision(decision):
    """The exact bytes a signature must cover: the decision, canonically encoded."""
    return json.dumps(decision, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def record_index(rows, key, label):
    result = {row[key]: row for row in rows}
    require(len(rows) == len(result), f"{label}: duplicate {key}")
    return result


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(tuple(reader.fieldnames or ()) == COLUMNS[path.name], f"{path.name}: header mismatch")
        rows = list(reader)
    require(rows and all(None not in row and all(v and v.strip() == v for v in row.values())
                         for row in rows), f"{path.name}: missing, empty, or padded fields")
    return rows


def paragraph_text(element):
    return "".join(node.text or "" for node in element.findall(".//w:t", NAMESPACE))


def publication(path):
    """Read the SRS's native Word headings, labelled fields and data tables."""
    with ZipFile(path) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
        furniture = sorted(name for name in archive.namelist()
                           if re.fullmatch(r"word/(?:header|footer)\d*\.xml", name))
        furniture_text = " ".join(
            paragraph_text(ET.fromstring(archive.read(name))) for name in furniture)
    tables = {}
    requirements, clauses = [], []
    current = None
    clause = None
    for element in document.find("w:body", NAMESPACE):
        if element.tag.endswith("}tbl"):
            rows = [[paragraph_text(cell) for cell in row.findall("w:tc", NAMESPACE)]
                    for row in element.findall("w:tr", NAMESPACE)]
            # A zero-row table (legal OOXML) or a row without cells has no header
            # to classify by; refuse explicitly instead of indexing rows[0].
            require(rows and rows[0],
                    f"{path.name}: a table with no rows or no cells cannot be classified")
            if rows[0] == ["Need", "Engineering problem to address"]:
                require("needs" not in tables, "duplicate needs table")
                tables["needs"] = [{"ID": key, "Need": value} for key, value in rows[1:]]
            elif rows[0] == ["Term", "Meaning"] and any(key.startswith("SELECTED:") for key, _ in rows[1:]):
                require("vocabulary" not in tables, "duplicate vocabulary table")
                tables["vocabulary"] = [
                    {"Condition": key, "Meaning": value,
                     "Kind": "activation" if key.startswith("SELECTED:") else "qualifier"}
                    for key, value in rows[1:]
                ]
            else:
                # A supporting table may explain, but normative text placed here
                # would escape the register comparison below.
                body = " ".join(cell for row in rows[1:] for cell in row)
                require("shall" not in body.casefold(),
                        f"supporting table {rows[0][0]!r} carries normative text")
            continue
        if not element.tag.endswith("}p"):
            continue
        text = paragraph_text(element)
        style = element.find("w:pPr/w:pStyle", NAMESPACE)
        style_name = style.get(f"{{{NAMESPACE['w']}}}val") if style is not None else ""
        if style_name.startswith("Heading"):
            current = None
            if style_name == "Heading3" and re.fullmatch(REQ_ID, text):
                current = {"ID": text}
                requirements.append(current)
            continue
        if current is None:
            continue
        require(not element.findall(".//w:drawing", NAMESPACE)
                and not element.findall(".//w:pict", NAMESPACE),
                f"{current['ID']}: a figure inside a requirement record is not compared")
        if not text.strip():
            continue
        # Every paragraph of a requirement record must be a recognised field, so
        # no normative sentence can sit outside the comparison.
        require("  " in text, f"{current['ID']}: unrecognised paragraph in the record: {text[:60]!r}")
        label, value = text.split("  ", 1)
        if label == "Allocation":
            parts = value.split(" · ")
            require(len(parts) == 4, f"{current['ID']}: malformed allocation")
            require(not {"Scope", "Gate", "Owner", "Profile"} & set(current),
                    f"{current['ID']}: duplicate Allocation in publication")
            scope, gate, owner, profile = parts
            current.update(Scope=scope, Gate=gate, Owner=owner, Profile=profile)
        elif label == "Applicability":
            require("Applicability" not in current, f"{current['ID']}: duplicate Applicability in publication")
            applicability, _, claim = value.removesuffix(".").partition(". Claim scope: ")
            current.update(Applicability=applicability, Claim_scope=claim)
        elif label in {"Requirement", "Acceptance"}:
            require(label not in current, f"{current['ID']}: duplicate {label} in publication")
            current[label] = value
        elif label == "Verification":
            require("Verification_method" not in current,
                    f"{current['ID']}: duplicate Verification in publication")
            current["Verification_method"] = value
        elif label == "Stakeholder need":
            require("Stakeholder_needs" not in current,
                    f"{current['ID']}: duplicate Stakeholder need in publication")
            needs = value.split(" · ")
            current.update(Parent=needs[0], Stakeholder_needs=";".join(needs))
        elif re.fullmatch(rf"{CLAUSE_ID} · .+", label):
            identifier, scope = label.split(" · ", 1)
            clause = dict(Clause_ID=identifier, Parent_ID=current["ID"],
                          Scope=scope, Requirement=value)
            clauses.append(clause)
        elif label == "Clause acceptance":
            require(clause and clause["Parent_ID"] == current["ID"] and
                    "Acceptance" not in clause, f"{current['ID']}: orphan clause acceptance")
            clause["Acceptance"] = value
        else:
            require(False, f"{current['ID']}: unrecognised field {label!r} in the record")
    require(set(tables) == {"needs", "vocabulary"},
            "the document does not contain exactly one needs table and one vocabulary table")
    return (requirements, clauses, tables["needs"], tables["vocabulary"],
            paragraph_text(document) + "\n" + furniture_text)


def validate_approval(payload, manifest, directory, allowed_signers, require_approved,
                      expected_signers=None):
    approval = json.loads((directory / "approval.json").read_bytes())
    require(set(approval) == {"decision", "signature"}, "approval fields")
    decision = approval["decision"]
    expected = {
        "baseline": BASELINE,
        "change_request": manifest["change_request"],
        "approval_scope": SCOPE,
        "manifest_sha256": sha256(payload),
        "artifact_sha256": manifest["artifact_sha256"],
        "acceptance_evidence": "NOT RUN",
    }
    require(all(decision.get(k) == v for k, v in expected.items()), "approval/hash binding")
    require(set(decision) == {*expected, "status", "signer", "approved_at", "selected_scope"},
            "approval decision fields")
    status = decision["status"]
    require(status in APPROVAL_STATES,
            f"approval status {status!r} is outside the controlled states "
            + "/".join(sorted(APPROVAL_STATES)))
    anchor = anchor_state(allowed_signers)
    if status == "PENDING":
        # Evidence requirement of PENDING: the record asserts no assent. An empty
        # anchor here is expected and is reported, not treated as a pass.
        require(approval["signature"] is None and all(decision[k] is None for k in
                PENDING_EVIDENCE), "pending approval claims assent")
        require(not require_approved, f"signed requirements approval is pending "
                f"(trust anchor: {anchor['state']}: {anchor['reason']})")
        return {"status": "PENDING", "anchor": anchor, "signature": "NOT RUN",
                "detail": "no signature to check while the approval is pending"}
    # Reached only in the APPROVED state, so an approved baseline is verifiable:
    # the gate is not a tautology that only ever passes while nothing is approved.
    require(allowed_signers is not None,
            "an approved record requires its own authorized allowed-signers file"
            + (f" at {expected_signers}" if expected_signers else ""))
    timestamp = decision["approved_at"]
    require(isinstance(timestamp, str) and
            re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", timestamp),
            "approval timestamp must be UTC")
    try:
        datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise ValueError(f"approval timestamp is not a real calendar instant: {timestamp}") from None
    require(isinstance(decision["selected_scope"], str) and decision["selected_scope"].strip(),
            "approved scope is required")
    require(isinstance(decision["signer"], str) and re.fullmatch(r"[A-Za-z0-9@._-]+", decision["signer"]),
            "invalid approval signer")
    require(isinstance(approval["signature"], str) and approval["signature"].startswith("-----BEGIN SSH SIGNATURE-----"),
            "missing SSH signature")
    # APPROVED is accepted only by a signature that passes this revision's own
    # anchor: a sibling revision's file is not consulted, a missing anchor is
    # NOT RUN rather than skipped, and a malformed anchor refuses to conclude.
    require(anchor["state"] != "NOT RUN",
            f"approval signature check is NOT RUN: {anchor['reason']}"
            + (f"; expected at {display(expected_signers)}" if expected_signers else ""))
    require(not anchor["problems"], "trust anchor is malformed: " + "; ".join(anchor["problems"]))
    verdict, detail = verify_approval_signature(decision, approval["signature"], anchor)
    require(verdict == "PASS", f"approval signature rejected: {detail}")
    return {"status": "APPROVED", "anchor": anchor, "signature": verdict, "detail": detail}


def validate(allowed_signers=None, require_approved=False):
    directory = ROOT / DIR
    require({p.name for p in directory.iterdir()} == FILES | {"manifest.json", "approval.json"},
            "snapshot files differ from controlled inventory")
    for baseline, commit in LEGACY_COMMITS.items():
        require(git("rev-parse", f"{commit}^{{commit}}").decode().strip() == commit,
                f"{baseline}: historical baseline commit does not resolve")
        require(git("rev-parse", f"{commit}^{{tree}}").decode().strip() == LEGACY_TREES[baseline],
                f"{baseline}: historical baseline tree changed")
    old = list(csv.DictReader(io.StringIO(git("show", f"{LEGACY_COMMITS['requirements-v1.0.0']}:{OLD_REGISTER}").decode())))
    old_ids = record_index(old, "ID", "v1.0.0")
    manifest_bytes = (directory / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    require(manifest["schema"] == 2 and manifest["baseline"] == BASELINE and
            manifest["canonical_register"] == (DIR / "requirements.csv").as_posix() and
            manifest["approval_scope"] == SCOPE and manifest["counts"] == COUNTS and
            manifest["historical_baselines"] == LEGACY_COMMITS and
            manifest["change_request"] == ACTIVE_CHANGE_REQUEST,
            "manifest identity, scope, provenance or counts")
    actual_blobs = {(DIR / name).as_posix(): git_blob((directory / name).read_bytes())
                    for name in sorted(FILES)}
    require(manifest["controlled_file_git_blobs"] == actual_blobs, "controlled Git blob mismatch")
    require(manifest["artifact_sha256"] == {name: sha256((directory / name).read_bytes())
                                            for name in ARTIFACTS}, "artifact SHA-256 mismatch")

    req, clauses, needs, vocab, trace, mapping = [
        read_csv(directory / name) for name in COLUMNS
    ]
    actual = dict(requirements=len(req), clauses=len(clauses), needs=len(needs),
                  activation_conditions=sum(row["Kind"] == "activation" for row in vocab),
                  scope_qualifiers=sum(row["Kind"] == "qualifier" for row in vocab),
                  trace_rows=len(trace), historical_mapping_rows=len(mapping))
    require(actual == COUNTS and len(vocab) == VOCABULARY_ROWS, "record count mismatch")
    req_ids = record_index(req, "ID", "requirements")
    need_ids = record_index(needs, "ID", "needs")
    vocabulary = record_index(vocab, "Condition", "vocabulary")
    clauses_by_id = record_index(clauses, "Clause_ID", "clauses")
    require(set(need_ids) == {f"N{i:02}" for i in range(1, 55)}, "need IDs must be N01–N54")
    require(all((row["Kind"] == "activation") == row["Condition"].startswith("SELECTED:")
                for row in vocab), "vocabulary kind")
    approval_status = json.loads((directory / "approval.json").read_bytes())["decision"]["status"]
    for row in req:
        identifier = row["ID"]
        links = row["Stakeholder_needs"].split(";")
        require(re.fullmatch(REQ_ID, identifier) and row["Parent"] == links[0] and
                set(links) <= need_ids.keys() and len(links) == len(set(links)), f"{identifier}: ID or needs")
        require(row["Scope"] in SCOPES and row["Gate"] in GATES and row["Owner"] in OWNERS
                and controlled_profile(row["Profile"]),
                f"{identifier}: scope, gate, owner or profile outside the controlled vocabulary")
        require(controlled_method(row["Verification_method"]),
                f"{identifier}: unrecognised verification method {row['Verification_method']!r}")
        require(set(row["Applicability"].split(" / ")) <= vocabulary.keys(),
                f"{identifier}: unknown applicability condition")
        require(row["Status"] == ("DRAFT" if approval_status == "PENDING" else "BASELINED") and row["Evidence"] == "NOT RUN" and
                "shall" in row["Requirement"].casefold(), f"{identifier}: baseline or normative field")
    for row in clauses:
        identifier = row["Clause_ID"]
        require(re.fullmatch(CLAUSE_ID, identifier) and identifier.rsplit(".", 1)[0] == row["Parent_ID"]
                and row["Parent_ID"] in req_ids and row["Scope"] in SCOPES,
                f"{identifier}: clause parent, ID or scope outside the controlled values")
    trace_by_req = record_index(trace, "Requirement_ID", "trace")
    record_index(trace, "Verification_ID", "trace")
    require(trace_by_req.keys() == req_ids.keys(), "trace must cover exactly the register")
    for key, row in trace_by_req.items():
        require(row == dict(Requirement_ID=key, Verification_ID=f"V-{key}",
                            Method=req_ids[key]["Verification_method"], Evidence="NOT RUN"),
                f"{key}: verification method, ID or evidence drift")
    require(record_index(mapping, "Old_ID", "mapping").keys() == old_ids.keys(), "historical mapping coverage")
    for row in mapping:
        key = row["Old_ID"]
        primary = row["Primary_ID"]
        successors = row["Successor_IDs"].split(";")
        require(successors[0] == primary and set(successors) <= req_ids.keys() and
                len(successors) == len(set(successors)), f"{key}: invalid successor")
        require((primary == key) == (key in req_ids) and
                (row["Disposition"] == "CONSOLIDATED") == (key != primary),
                f"{key}: invalid mapping disposition")
        require(row["Disposition"] in MAPPING_DISPOSITIONS, f"{key}: unrecognised mapping disposition")
        require(row["Review"] in MAPPING_REVIEW_STATES, f"{key}: unsubstantiated mapping review state")
        for field in ("Statement", "Acceptance"):
            source_field = "Requirement" if field == "Statement" else field
            comparison = "IDENTICAL" if old_ids[key][source_field] == req_ids[primary][source_field] else "REVISED"
            require(row[field] == comparison, f"{key}: stale {field.lower()} comparison")

    doc_req, doc_clauses, doc_needs, doc_vocab, full_text = publication(directory / "software-requirements.docx")
    compare_fields = set(COLUMNS["requirements.csv"]) - {"Status", "Evidence"}
    require(doc_req == [{k: row[k] for k in compare_fields} for row in req],
            "DOCX requirement text or metadata differs from canonical register")
    require((doc_clauses, doc_needs, doc_vocab) == (clauses, needs, vocab),
            "DOCX clauses, needs or vocabulary differ from canonical data")
    references = set(re.findall(rf"\b(?:{CLAUSE_ID}|{REQ_ID})\b", full_text))
    require(not references - req_ids.keys() - clauses_by_id.keys() - {"ZARC-SRS-5"},
            f"publication references unknown or legacy IDs: {references - req_ids.keys() - clauses_by_id.keys() - {'ZARC-SRS-5'}}")
    result = validate_approval(manifest_bytes, manifest, directory, allowed_signers,
                              require_approved, default_signers_path())
    anchor = result["anchor"]
    print(f"PASS: {len(req)} requirements, {len(clauses)} clauses, {len(mapping)} historical "
          f"dispositions; DOCX rendering and artifact hashes match. Approval: {result['status']}; "
          f"trust anchor: {anchor['state']} ({anchor['reason']}); signature check: "
          f"{result['signature']} ({result['detail']}); acceptance: NOT RUN.")
    print("What this does not prove: approval state and anchor describe the requirements baseline "
          "only. Register and trace Evidence stay NOT RUN in both states, and no document text, "
          "including an APPROVED record, promotes them; acceptance needs recorded verification "
          "evidence, which this snapshot does not carry.")
    print("Compared: every requirement record field, clause row, need, vocabulary row, data table and "
          "identifier reference in the DOCX body, header and footer. Not compared: explanatory prose, "
          "cover wording and figure content; supporting tables are only required to carry no normative "
          "text. The PDF is covered by its recorded digest, not by textual equivalence here "
          "(src/engineering/tooling/publication/verify_publications.py performs that "
          "comparison).")


def main():
    """Run the snapshot check and report the approval state machine's verdict.

    Which trust anchor is used, in precedence order: `--allowed-signers`, then
    `ZARC_REQUIREMENTS_ALLOWED_SIGNERS`, then the repository anchor named by
    `default_signers_path()`. The first two are out-of-band and are useful to CI
    and to a signer rehearsing a decision: they prove that the signature was made
    by a key the *operator of that run* supplied. They do not prove that the
    repository admitted that key, so an approval that only ever verifies against
    an out-of-band anchor is still unauthorized in the recorded sense — see
    `.github/allowed-signers/README.md` and the SIGNERS field of
    `src/engineering/tooling/pipeline/verify_freeze_readiness.py`.

    The states are coupled to the register on purpose: PENDING means the rows are
    DRAFT, APPROVED means the amendment that sets them BASELINED was made and is
    the thing that was signed. Acceptance evidence is NOT RUN in both states.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-approved", action="store_true")
    parser.add_argument("--allowed-signers", type=Path)
    args = parser.parse_args()
    signers = args.allowed_signers
    try:
        # Protected CI variables provide a trust root without putting signing keys in the snapshot.
        env_signers = os.environ.get("ZARC_REQUIREMENTS_ALLOWED_SIGNERS")
        with tempfile.TemporaryDirectory() as tmp:
            if signers is None and env_signers:
                signers = Path(tmp) / "allowed_signers"
                signers.write_text(env_signers + "\n", encoding="utf-8")
            if signers is None:
                # Each revision must establish its own authorization; an earlier
                # baseline's signer file is never reused implicitly.
                repository_signers = default_signers_path()
                if repository_signers.is_file():
                    signers = repository_signers
            validate(signers, args.require_approved)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"requirements 5.0.0: {error}\n")


if __name__ == "__main__":
    main()
