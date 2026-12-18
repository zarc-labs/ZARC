# SPDX-License-Identifier: Apache-2.0
"""Recompute requirements freeze readiness from live repository artifacts.

Audit gap G7-06: the freeze state existed only as a hand record. The snapshot at
``docs/governance/audit-snapshots/2026-12-13-requirements-freeze-readiness.json``
carries ``publication_sha256 = "NOT INDEPENDENTLY RECOMPUTED"`` and
``semantic_review = "NOT COMPLETED"``, and no command in the repository could say
on demand whether a freeze is ready. A hand record cannot be re-run, so this gate
recomputes every field from the bytes in the checkout:

* the controlled approval record, its binding to the live manifest and artifacts,
  and the revision-specific signer authorization that record would need;
* the register publication digest, recomputed and compared with what is recorded;
* the owner's freeze direction and the state of each gate it enumerates (F01-F12);
* the review queues: change-request dispositions, blanket allocations, clause
  reviews and the per-requirement semantic review records;
* the architecture review record's own statement about independent review, and the
  status the controlled register carries for every obligation;
* the freeze-readiness snapshot itself, so a stale hand record is reported rather
  than trusted.

A field passes only on evidence this module can recompute. Recorded words such as
``PENDING``, ``PARTIAL``, ``HOLD`` or ``NOT RECORDED`` keep their field open, and a
record that claims more than the live bytes support is an open item, never a pass.

Exit status is 0 when every field passes, 1 when the register is not ready (a
measured verdict, so a not-ready run is a sound result that reports every open item
by ID), and 2 when a controlled input is missing or malformed and nothing could be
measured. Readiness to freeze is not approval, independent review, product
acceptance or certification; nothing here signs, tags or promotes any status.

Run:  python -m engineering pipeline verify-freeze-readiness
"""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from engineering.local_exchange.serialization import git_blob_sha1, sha256_bytes
from engineering.tooling.verification import verify_requirement_review as semantic

ROOT = Path(__file__).resolve().parents[4]
REPORT_SCHEMA = "zarc.freeze-readiness/1"
SNAPSHOT_SCHEMA = "zarc.requirements-freeze-readiness-snapshot/1"
DIRECTION_SCHEMA = "zarc.requirements-freeze-direction/1"

REQ_DIR = Path("docs/requirements/5.0.0")
MANIFEST = REQ_DIR / "manifest.json"
APPROVAL = REQ_DIR / "approval.json"
REQUIREMENTS_CSV = REQ_DIR / "requirements.csv"
CLAUSES_CSV = REQ_DIR / "clauses.csv"
TRACE_CSV = REQ_DIR / "trace.csv"
DIRECTION = Path("docs/governance/requirements-freeze-direction-2026-12-12.json")
SNAPSHOT = Path("docs/governance/audit-snapshots/2026-12-13-requirements-freeze-readiness.json")
GOVERNANCE_DIR = Path("docs/governance")
CR_GLOB = "cr-*-direction.json"
ARCH_DIR = Path("docs/architecture/5.0.0")
ARCH_BASELINE = ARCH_DIR / "baseline.json"
REVIEW_DIR = ARCH_DIR / "review"
REVIEW_RECORD = REVIEW_DIR.parent / "review-record.md"
CHANGE_REQUESTS = ARCH_DIR / "24-change-requests.md"
ALLOCATION_CSV = REVIEW_DIR / "allocation-review.csv"
CLAUSE_CSV = REVIEW_DIR / "clause-review.csv"
REQUIREMENT_REVIEW_GLOB = "requirements-*.csv"
SIGNERS_DIR = Path(".github/allowed-signers")
APPROVAL_NAMESPACE = "zarc-requirements-approval"
SIGNATURE_PREFIX = "-----BEGIN SSH SIGNATURE-----"

# A freeze gate is closed only by an explicit closing word. Anything else — OPEN,
# PARTIAL, PENDING, NOT VERIFIED — stays open, and an unmapped token stays open too,
# because a gate that tolerates an unknown word closes on whatever it says.
GATE_SATISFIED_STATES = {"CLOSED", "SATISFIED", "COMPLETE", "COMPLETED"}
# The status the controlled requirements verifier moves a row to once the revision is
# approved; DRAFT is by definition not a frozen obligation.
BASELINED_STATUS = "BASELINED"
UNREVIEWED = "UNREVIEWED"
PENDING_DISPOSITION = "OWNER_DISPOSITION_PENDING"
RECORDED = "RECORDED"
NOT_RECORDED = "NOT RECORDED"
PLACEHOLDER = re.compile(r"NOT INDEPENDENTLY RECOMPUTED|NOT COMPLETED")
CR_ROW = re.compile(r"^\|\s*(CR-\d{3})\b(.*)$")
REVIEW_ROW = re.compile(r"^\|\s*(RF-\d{3})\b(.*)$")
COMMIT_ID = re.compile(r"[a-f0-9]{40}")
MAX_ITEMS_PER_FIELD = 12
MAX_DETAIL = 240


class Refused(Exception):
    """A controlled input is absent or malformed, so no readiness verdict exists."""


def digest(data: bytes) -> str:
    """Byte identity through the single canonical helper (MD-D2A-18); same digest."""
    return sha256_bytes(data)


def git_blob(data: bytes) -> str:
    """Git blob object identity through the canonical helper (MD-D2A-18).

    The private copy here (`sha1(b"blob %d\0" % len(data) + data)`) builds the exact
    same byte stream as the shared helper, so every blob comparison below is
    unchanged; only the duplicate implementation is removed.
    """
    return git_blob_sha1(data)


def rel(root: Path, path) -> str:
    """Repo-relative POSIX path, so a report never embeds a developer's absolute path."""
    target = Path(path)
    if not target.is_absolute():
        return target.as_posix()
    try:
        return target.relative_to(Path(root)).as_posix()
    except ValueError:
        return target.as_posix()


def cells_after(line: str, match: re.Match) -> list[str]:
    """The markdown table cells following the leading identifier cell."""
    return [cell.strip() for cell in match.group(2).split("|") if cell.strip()]


def emit(message: str, stream=None) -> None:
    """Write one line through whatever codec the destination can actually hold.

    Open items quote governance prose, which is not guaranteed to be ASCII, and a
    Windows console codec raises on an unencodable character instead of printing the
    verdict. Only the characters the destination cannot encode are escaped, so a
    UTF-8 CI log keeps the original text and a cp1252 terminal still gets a verdict.
    """
    target = sys.stdout if stream is None else stream
    encoding = getattr(target, "encoding", None) or "ascii"
    try:
        message.encode(encoding)
    except (UnicodeEncodeError, LookupError):
        message = message.encode(encoding, "backslashreplace").decode(encoding, "replace")
    target.write(message + "\n")


def head_commit(root: Path) -> str:
    """The revision under review; absent history is reported, never assumed."""
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(root),
                                capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return "UNAVAILABLE"
    text = result.stdout.decode("ascii", "replace").strip()
    return text if COMMIT_ID.fullmatch(text) else "UNAVAILABLE"


class Inputs:
    """Every controlled input this gate reads, loaded once and refused if unusable."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.manifest = self.json(MANIFEST)
        self.approval = self.json(APPROVAL)
        self.direction = self.json(DIRECTION)
        self.snapshot = self.json(SNAPSHOT)
        self.baseline = self.json(ARCH_BASELINE)
        self.requirements = self.csv(REQUIREMENTS_CSV)
        self.clauses = self.csv(CLAUSES_CSV)
        self.trace = self.csv(TRACE_CSV)
        self.allocation = self.csv(ALLOCATION_CSV)
        self.clause_reviews = self.csv(CLAUSE_CSV)
        self.requirement_review_files = sorted(
            self.root / REVIEW_DIR / path.name for path in
            (self.root / REVIEW_DIR).glob(REQUIREMENT_REVIEW_GLOB)
            if (self.root / REVIEW_DIR).is_dir())
        if not self.requirement_review_files:
            raise Refused(f"{rel(self.root, self.root / REVIEW_DIR)}: no "
                          f"{REQUIREMENT_REVIEW_GLOB} semantic review records exist")
        self.requirement_reviews = [row for path in self.requirement_review_files
                                    for row in self.csv(path)]
        self.cr_directions = self.cr_direction_documents()
        self.change_requests = self.change_request_table()
        self.review_record = self.text(REVIEW_RECORD)
        if self.direction.get("schema") != DIRECTION_SCHEMA:
            raise Refused(f"{rel(self.root, DIRECTION)}: unsupported schema "
                          f"{self.direction.get('schema')!r}")
        if self.snapshot.get("schema") != SNAPSHOT_SCHEMA:
            raise Refused(f"{rel(self.root, SNAPSHOT)}: unsupported schema "
                          f"{self.snapshot.get('schema')!r}")
        if not self.direction.get("gates"):
            raise Refused(f"{rel(self.root, DIRECTION)}: no readiness gates recorded")
        for label, rows in (("requirements register", self.requirements),
                            ("change-request directions", self.cr_directions)):
            if not rows:
                raise Refused(f"{label}: no records to evaluate")

    def bytes_of(self, relative) -> bytes:
        path = self.root / relative
        if not path.is_file():
            raise Refused(f"missing input: {rel(self.root, path)}")
        return path.read_bytes()

    def text(self, relative) -> str:
        return self.bytes_of(relative).decode("utf-8")

    def json(self, relative):
        raw = self.bytes_of(relative)
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError as error:
            raise Refused(f"{rel(self.root, self.root / relative)}: malformed JSON: {error}") from error

    def csv(self, relative) -> list[dict]:
        path = self.root / relative
        if not path.is_file():
            raise Refused(f"missing input: {rel(self.root, path)}")
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
        except (OSError, csv.Error) as error:
            raise Refused(f"{rel(self.root, path)}: unreadable CSV: {error}") from error
        if not rows or any(value is None for row in rows for value in row.values()):
            raise Refused(f"{rel(self.root, path)}: empty rows or ragged width")
        return rows

    def cr_direction_documents(self) -> list[dict]:
        documents = []
        for path in sorted((self.root / GOVERNANCE_DIR).glob(CR_GLOB)):
            identifier = re.match(r"(cr-\d{3})", path.stem)
            documents.append({"document": rel(self.root, path),
                              "id": identifier.group(1).upper() if identifier else path.stem.upper(),
                              "record": self.json(path)})
        return documents

    def change_request_table(self) -> dict[str, str]:
        """ARC-024 rows as published: change-request ID to its recorded disposition."""
        result = {}
        for line in self.text(CHANGE_REQUESTS).splitlines():
            match = CR_ROW.match(line.strip())
            if match and match.group(2).rstrip().endswith("|"):
                cells = cells_after(line, match)
                result[match.group(1).upper()] = cells[-1] if cells else ""
        return result


def item(item_id: str, detail: str) -> dict:
    text = " ".join(str(detail).split())
    return {"id": item_id, "detail": text if len(text) <= MAX_DETAIL
            else text[:MAX_DETAIL - 3] + "..."}


def field(identifier: str, title: str, sources, open_items: list[dict], metrics: dict) -> dict:
    return {"id": identifier, "title": title, "satisfied": not open_items,
            "sources": sorted({Path(entry).as_posix() for entry in set(sources)}),
            "open_items": open_items, "metrics": metrics}


def approval_decision(inputs: Inputs) -> dict:
    decision = inputs.approval.get("decision")
    if not isinstance(decision, dict):
        raise Refused(f"{rel(inputs.root, APPROVAL)}: no decision block")
    return decision


def approval_state(inputs: Inputs) -> dict:
    """APPROVAL: a freeze needs an approved, signed decision, not a pending one."""
    sources = {APPROVAL}
    decision = approval_decision(inputs)
    open_items = []
    if decision.get("status") != "APPROVED":
        open_items.append(item("APPROVAL-STATUS",
                               f"approval.json decision.status is {decision.get('status')!r}; freeze "
                               "requires 'APPROVED'. An owner direction is not an approval "
                               "(approval_vocabulary: OWNER_DIRECTION and FORMAL_APPROVAL are "
                               "different acts)."))
    for name in ("signer", "approved_at", "selected_scope"):
        value = decision.get(name)
        if not (isinstance(value, str) and value.strip()):
            open_items.append(item(f"APPROVAL-{name.upper()}",
                                   f"approval.json decision.{name} is {value!r}; an approved decision "
                                   "names its signer, its UTC instant and its selected scope"))
    signature = inputs.approval.get("signature")
    if not isinstance(signature, str) or not signature.startswith(SIGNATURE_PREFIX):
        open_items.append(item("APPROVAL-SIGNATURE",
                               f"approval.json signature is "
                               f"{'null' if signature is None else 'not a detached SSH signature block'}; a detached OpenSSH Ed25519 signature "
                               "bound to the canonical decision bytes is required, and none has ever "
                               "been created (formal-approval-mechanism: actual_signatures_created 0)"))
    return field("APPROVAL", "Controlled requirements approval is signed", sources, open_items,
                 {"recorded_status": decision.get("status"),
                  "recorded_signer": decision.get("signer"),
                  "recorded_approved_at": decision.get("approved_at"),
                  "recorded_selected_scope": decision.get("selected_scope"),
                  "baseline": decision.get("baseline"),
                  "acceptance_evidence": decision.get("acceptance_evidence")})


def binding_state(inputs: Inputs) -> dict:
    """BINDING: the approval must bind the exact bytes that are in the checkout."""
    sources = {APPROVAL, MANIFEST, ARCH_BASELINE}
    decision = approval_decision(inputs)
    computed = digest(inputs.bytes_of(MANIFEST))
    open_items = []
    recorded = decision.get("manifest_sha256")
    if recorded != computed:
        open_items.append(item("BINDING-MANIFEST",
                               f"approval.json decision.manifest_sha256 is {recorded!r} but the live "
                               f"{rel(inputs.root, inputs.root / MANIFEST)} hashes to {computed}"))
    recorded_artifacts = decision.get("artifact_sha256") or {}
    for name, expected in sorted(recorded_artifacts.items()):
        path = REQ_DIR / name
        try:
            actual = digest(inputs.bytes_of(path))
        except Refused as error:
            open_items.append(item(f"BINDING-ARTIFACT-{name}", str(error)))
            continue
        if actual != expected:
            open_items.append(item(f"BINDING-ARTIFACT-{name}",
                                   f"approval.json binds {name} to {expected} but the checked-out bytes "
                                   f"hash to {actual}"))
    owner = inputs.baseline.get("maintainer_approval") or {}
    if owner.get("requirements_manifest_sha256") != computed:
        open_items.append(item("BINDING-BASELINE",
                               f"{rel(inputs.root, inputs.root / ARCH_BASELINE)} records "
                               f"requirements_manifest_sha256 {owner.get('requirements_manifest_sha256')!r}, "
                               f"the live manifest hashes to {computed}"))
    return field("BINDING", "Approval and architecture record bind the live bytes", sources,
                 open_items, {"manifest_sha256": computed,
                              "approval_manifest_sha256": recorded,
                              "baseline_manifest_sha256": owner.get("requirements_manifest_sha256"),
                              "artifacts_recorded": len(recorded_artifacts)})


def signers_state(inputs: Inputs) -> dict:
    """SIGNERS: each revision authorizes its own signers; a historic file is not consent."""
    baseline = approval_decision(inputs).get("baseline") or "unknown-baseline"
    target = inputs.root / SIGNERS_DIR / str(baseline)
    sources = {rel(inputs.root, target)}
    open_items = []
    principals = []
    if not target.is_file():
        open_items.append(item("SIGNERS-ABSENT",
                               f"no revision-specific allowed-signers file at {rel(inputs.root, target)}; "
                               f"the historic {SIGNERS_DIR.as_posix()}/requirements-v5.0.0 file "
                               "authorizes an earlier baseline and is not new authorization "
                               "(formal-approval-mechanism SIG-01)"))
    else:
        declared = []
        for line in target.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            declared.append(line.split()[0])
            if f'namespaces="{APPROVAL_NAMESPACE}"' not in line:
                open_items.append(item("SIGNERS-NAMESPACE",
                                       f"{rel(inputs.root, target)}: principal line does not bind "
                                       f'namespaces="{APPROVAL_NAMESPACE}": {line[:60]}'))
                continue
            principals.append(line.split()[0])
        if not declared:
            open_items.append(item("SIGNERS-EMPTY",
                                   f"{rel(inputs.root, target)} names no authorized principal for "
                                   f"namespace {APPROVAL_NAMESPACE}"))
    return field("SIGNERS", "An authorized principal exists for this exact revision", sources,
                 open_items, {"signers_file": rel(inputs.root, target),
                              "principals": sorted(principals), "baseline": baseline})


def publication_digest(inputs: Inputs, paths) -> str | None:
    """Identity of the exact published bytes of the controlled snapshot.

    Canonicalization is the repository's own input-identity convention (the path, a
    NUL, then the file bytes, in sorted path order, as in
    ``engineering.tooling.evidence.master_rtm.digest_of``), so the same set of bytes
    always produces the same digest and no hand record is consulted. Returns None when
    a declared controlled file is absent: a missing published file has no identity to
    compare, and that is an open readiness item rather than a refusal.
    """
    accumulator = sha256()
    for path in sorted(paths):
        target = inputs.root / path
        if not target.is_file():
            return None
        accumulator.update(str(path).replace("\\", "/").encode("ascii", "backslashreplace") + b"\0")
        accumulator.update(target.read_bytes())
    return accumulator.hexdigest()


def publication_state(inputs: Inputs) -> dict:
    """PUBLICATION: recompute the register publication digest; never inherit it."""
    sources = {MANIFEST, SNAPSHOT}
    open_items = []
    blob_drift, artifact_drift = [], []
    controlled = inputs.manifest.get("controlled_file_git_blobs") or {}
    for path, expected in sorted(controlled.items()):
        sources.add(path)
        target = inputs.root / path
        if not target.is_file():
            open_items.append(item(f"PUBLICATION-ABSENT-{path}", f"controlled file is absent: {path}"))
            continue
        actual = git_blob(target.read_bytes())
        if actual != expected:
            blob_drift.append(path)
            open_items.append(item(f"PUBLICATION-BLOB-{path}",
                                   f"{path}: manifest.json records git blob {expected}, the checked-out "
                                   f"bytes are {actual}"))
    for name, expected in sorted((inputs.manifest.get("artifact_sha256") or {}).items()):
        path = REQ_DIR / name
        sources.add(path)
        try:
            actual = digest(inputs.bytes_of(path))
        except Refused as error:
            open_items.append(item(f"PUBLICATION-ARTIFACT-{name}", str(error)))
            continue
        if actual != expected:
            artifact_drift.append(name)
            open_items.append(item(f"PUBLICATION-ARTIFACT-{name}",
                                   f"manifest.json binds {name} to {expected}, the checked-out bytes "
                                   f"hash to {actual}"))
    recorded = inputs.snapshot.get("publication_sha256")
    computed = publication_digest(inputs, controlled) if controlled else None
    if not controlled:
        open_items.append(item("PUBLICATION-EMPTY", "manifest.json declares no controlled files"))
    elif computed is None:
        pass  # an absent controlled file is already named by PUBLICATION-ABSENT-*
    elif not isinstance(recorded, str) or PLACEHOLDER.search(recorded):
        open_items.append(item("PUBLICATION-RECORDED",
                               f"{rel(inputs.root, SNAPSHOT)} records publication_sha256 as "
                               f"{recorded!r}; these bytes recompute to {computed}. The published "
                               "register identity has never been independently recomputed, so the "
                               "freeze record is unverified (audit gap G7-06)"))
    elif recorded != computed:
        open_items.append(item("PUBLICATION-MISMATCH",
                               f"{rel(inputs.root, SNAPSHOT)} records publication_sha256 "
                               f"{recorded!r} but this tree recomputes {computed}; the freeze record "
                               "and the published bytes disagree"))
    counts = inputs.manifest.get("counts") or {}
    for name, declared in sorted({"requirements": len(inputs.requirements),
                                  "clauses": len(inputs.clauses),
                                  "trace_rows": len(inputs.trace)}.items()):
        if counts.get(name) != declared:
            open_items.append(item(f"PUBLICATION-COUNTS-{name}",
                                   f"manifest.json declares {name}={counts.get(name)!r}, the register "
                                   f"holds {declared} rows"))
    return field("PUBLICATION", "Publication digest recomputes and is recorded", sources, open_items,
                 {"publication_sha256_computed": computed,
                  "publication_sha256_recorded": recorded,
                  "controlled_files": len(controlled), "blob_drift": blob_drift,
                  "artifact_drift": artifact_drift})


def snapshot_state(inputs: Inputs) -> dict:
    """SNAPSHOT: the hand record must still describe this checkout, pin for pin."""
    sources = {SNAPSHOT}
    open_items = []
    head = head_commit(inputs.root)
    drifted = []
    for pin in inputs.snapshot.get("pins") or []:
        path, expected = str(pin.get("path")), pin.get("expected")
        sources.add(path)
        target = inputs.root / path
        if not target.is_file():
            open_items.append(item(f"SNAPSHOT-ABSENT-{path}", f"snapshot pins {path}, which is absent"))
            continue
        actual = git_blob(target.read_bytes())
        if actual != expected or actual != pin.get("actual"):
            drifted.append(path)
            open_items.append(item(f"SNAPSHOT-PIN-{path}",
                                   f"snapshot pin for {path} records {expected} (observed "
                                   f"{pin.get('actual')}), this tree carries {actual}"))
    observed = {"requirements": len(inputs.requirements), "clauses": len(inputs.clauses),
                "trace": len(inputs.trace)}
    recorded_counts = inputs.snapshot.get("counts") or {}
    for name, live in sorted(observed.items()):
        if recorded_counts.get(name) != live:
            open_items.append(item(f"SNAPSHOT-COUNTS-{name}",
                                   f"snapshot records {name}={recorded_counts.get(name)!r}, the live "
                                   f"register holds {live}"))
    live_status: dict[str, int] = {}
    for row in inputs.requirements:
        live_status[row.get("Status", "")] = live_status.get(row.get("Status", ""), 0) + 1
    recorded_status = inputs.snapshot.get("status_counts") or {}
    if recorded_status and recorded_status != live_status:
        open_items.append(item("SNAPSHOT-STATUS-COUNTS",
                               f"snapshot records status_counts {json.dumps(recorded_status, sort_keys=True)}, "
                               f"the live register reports {json.dumps(live_status, sort_keys=True)}"))
    if not inputs.snapshot.get("pins"):
        open_items.append(item("SNAPSHOT-NOPINS", "snapshot records no file pins to recompute"))
    basis = inputs.snapshot.get("basis")
    return field("SNAPSHOT", "Freeze-readiness snapshot still reproduces at this revision", sources,
                 open_items, {"snapshot_basis": basis, "source_commit": head,
                              "snapshot_is_current_revision": basis == head,
                              "drifted_pins": drifted,
                              "manifest_blob_recorded": inputs.snapshot.get("manifest_blob"),
                              "manifest_blob_current": git_blob(inputs.bytes_of(MANIFEST)),
                              "approval_blob_recorded": inputs.snapshot.get("approval_blob"),
                              "approval_blob_current": git_blob(inputs.bytes_of(APPROVAL))})


def direction_state(inputs: Inputs) -> dict:
    """DIRECTION: the owner's own freeze stance must have moved off HOLD."""
    sources = {DIRECTION}
    open_items = []
    stance = inputs.direction.get("freeze_readiness")
    if stance != "READY":
        open_items.append(item("DIRECTION-STANCE",
                               f"requirements-freeze-direction records freeze_readiness {stance!r}; the "
                               "owner's controlled direction must lift the hold before a freeze is "
                               "invoked, and its own rule is that every readiness gate below must "
                               "close first"))
    if inputs.direction.get("status") != "OWNER_DIRECTION_CONFIRMED":
        open_items.append(item("DIRECTION-STATUS",
                               f"requirements-freeze-direction status is "
                               f"{inputs.direction.get('status')!r}, not OWNER_DIRECTION_CONFIRMED"))
    return field("DIRECTION", "Owner freeze direction has lifted the hold", sources, open_items,
                 {"freeze_readiness": stance, "direction_status": inputs.direction.get("status"),
                  "recorded_acceptance": inputs.direction.get("acceptance")})


def gates_state(inputs: Inputs) -> dict:
    """GATES: every readiness gate the direction enumerates must be explicitly closed."""
    sources = {DIRECTION}
    open_items = []
    states, open_gates = {}, []
    for gate in inputs.direction.get("gates") or []:
        gate_id = str(gate.get("id"))
        state = gate.get("state")
        states[gate_id] = state
        if state not in GATE_SATISFIED_STATES:
            open_gates.append(gate_id)
            open_items.append(item(gate_id,
                                   f"{gate.get('gate', gate_id)}: recorded state {state!r}; next step on "
                                   f"record: {gate.get('next', 'none recorded')}"))
    return field("GATES", "Freeze direction gates F01-F12 are closed", sources, open_items,
                 {"gates": len(states), "open_gates": open_gates, "recorded_states": states})


def change_request_state(inputs: Inputs) -> dict:
    """CHANGE_REQUESTS: every technical CR disposition must be recorded, not Proposed."""
    sources = {CHANGE_REQUESTS}
    open_items = []
    dispositions = {}
    for entry in inputs.cr_directions:
        document, identifier, record = entry["document"], entry["id"], entry["record"]
        sources.add(document)
        disposition = record.get("formal_change_request_disposition")
        dispositions[identifier] = disposition
        if disposition is None:
            open_items.append(item(identifier, f"{document} records no "
                                   "formal_change_request_disposition"))
        elif str(disposition).strip().upper() == "OPEN":
            open_items.append(item(identifier,
                                   f"{document}: formal_change_request_disposition is OPEN; an owner "
                                   "direction is recorded but the controlled change-request "
                                   "disposition has not been made (freeze gate F02)"))
        published = inputs.change_requests.get(identifier)
        if published is not None and published.casefold() == "proposed" \
                and str(disposition).strip().upper() != "OPEN":
            open_items.append(item(identifier,
                                   f"{rel(inputs.root, inputs.root / CHANGE_REQUESTS)} still lists "
                                   f"{identifier} as '{published}' although {document} records "
                                   f"{disposition}; the publication is behind the disposition"))
    untracked = sorted(set(inputs.change_requests) - set(dispositions))
    if untracked:
        open_items.append(item("CHANGE-REQUESTS-UNTRACKED",
                               "ARC-024 publishes change requests with no governance direction "
                               "document: " + ", ".join(untracked)))
    return field("CHANGE_REQUESTS", "Technical change-request dispositions are closed", sources,
                 open_items, {"direction_documents": len(inputs.cr_directions),
                              "published_rows": len(inputs.change_requests),
                              "dispositions": dispositions})


def allocation_state(inputs: Inputs) -> dict:
    """ALLOCATION: a blanket allocation is debt until a disposition is recorded.

    The field requires a reviewer identity, a date and a non-`UNREVIEWED` disposition. The
    recorded identities are delegated owner dispositions executed by an agent, which this
    field accepts and which are not an independent human review; independence stays OPEN.
    """
    sources = {ALLOCATION_CSV}
    open_items, outstanding = [], []
    for row in inputs.allocation:
        identifier = row.get("Requirement_ID", "")
        disposition = (row.get("Review_Disposition") or "").strip()
        if not disposition or disposition == UNREVIEWED:
            outstanding.append(identifier)
            open_items.append(item(identifier,
                                   f"blanket allocation by {row.get('Winning_Rule_ID', '?')} has no "
                                   f"recorded review disposition ({disposition or 'absent'})"))
            continue
        if not (row.get("Reviewer") or "").strip():
            open_items.append(item(identifier, f"allocation disposition {disposition} names no "
                                   "Reviewer, so nobody is accountable for it (freeze gate F09)"))
        if not (row.get("Review_Date") or "").strip():
            open_items.append(item(identifier, f"allocation disposition {disposition} carries no "
                                   "Review_Date"))
    return field("ALLOCATION_REVIEW", "Every blanket allocation has a recorded disposition", sources,
                 open_items, {"records": len(inputs.allocation), "unreviewed": len(outstanding),
                              "unreviewed_ids": outstanding})


def clause_state(inputs: Inputs) -> dict:
    """CLAUSES: a candidate finding is not a disposition of it."""
    sources = {CLAUSE_CSV}
    open_items, pending = [], []
    for row in inputs.clause_reviews:
        identifier = row.get("Clause_ID", "")
        status = (row.get("Review_Status") or "").strip()
        if not status or PENDING_DISPOSITION in status:
            pending.append(identifier)
            open_items.append(item(identifier, f"clause review status is {status or 'absent'}; the owner "
                                   "disposition it waits on is not recorded (freeze gate F04)"))
    return field("CLAUSE_REVIEW", "Every independently scoped clause is dispositioned", sources,
                 open_items, {"records": len(inputs.clause_reviews), "pending": len(pending),
                              "pending_ids": pending})


def semantic_state(inputs: Inputs) -> dict:
    """SEMANTIC: individual review evidence must cover, bind and be dispositioned."""
    sources = {SNAPSHOT, REQUIREMENTS_CSV}
    sources.update(rel(inputs.root, path) for path in inputs.requirement_review_files)
    register = {row["ID"]: row for row in inputs.requirements}
    reviewed: dict[str, dict] = {}
    open_items, pending, unbound = [], [], []
    for row in inputs.requirement_reviews:
        identifier = row.get("Requirement_ID", "")
        if identifier in reviewed:
            open_items.append(item(identifier, "more than one semantic review record for the same "
                                   "requirement, so the disposition cannot be attributed"))
            continue
        reviewed[identifier] = row
        status = (row.get("Review_Status") or "").strip()
        if not status or PENDING_DISPOSITION in status:
            pending.append(identifier)
            open_items.append(item(identifier, f"semantic review status is {status or 'absent'}; a "
                                   "candidate finding only, with no human disposition recorded "
                                   "(freeze gate F01)"))
    for identifier in sorted(set(register) - set(reviewed)):
        open_items.append(item(identifier, "no individual semantic review record exists"))
    for identifier in sorted(set(reviewed) - set(register)):
        open_items.append(item(identifier, "semantic review record for a requirement the register does "
                              "not carry"))
    for identifier, row in sorted(reviewed.items()):
        if identifier in register and row.get("Reviewed_Basis") != semantic.basis(register[identifier]):
            unbound.append(identifier)
            open_items.append(item(identifier, "review basis digest does not reproduce from the current "
                                   "requirement text and acceptance criterion, so the review is stale"))
    recorded = inputs.snapshot.get("semantic_review")
    if not isinstance(recorded, str) or PLACEHOLDER.search(recorded) \
            or recorded.strip().casefold() not in {"complete", "completed"}:
        open_items.append(item("SEMANTIC-REVIEW-RECORDED",
                               f"{rel(inputs.root, SNAPSHOT)} records semantic_review as {recorded!r}; "
                               "the freeze record itself says the review is not complete, so no "
                               "completed semantic review is on record"))
    return field("SEMANTIC_REVIEW", "Individual semantic review is complete and dispositioned",
                 sources, open_items, {"register_rows": len(register),
                                       "review_records": len(reviewed),
                                       "review_files": [rel(inputs.root, path)
                                                        for path in inputs.requirement_review_files],
                                       "pending_ids": pending, "unbound_ids": unbound,
                                       "recorded_semantic_review": recorded})


def independent_state(inputs: Inputs) -> dict:
    """INDEPENDENT: the architecture record states whether its own review was independent."""
    sources = {ARCH_BASELINE, REVIEW_RECORD}
    open_items, unresolved = [], []
    owner = inputs.baseline.get("maintainer_approval") or {}
    for act in ("independent_review", "formal_requirements_signature"):
        if owner.get(act) != RECORDED:
            open_items.append(item(f"INDEPENDENT-{act.upper()}",
                                   f"{rel(inputs.root, inputs.root / ARCH_BASELINE)} records "
                                   f"maintainer_approval.{act} as {owner.get(act)!r}; a freeze requires "
                                   f"{RECORDED!r}"))
    if (owner.get("formal_freeze") or NOT_RECORDED) != NOT_RECORDED:
        open_items.append(item("FREEZE-ALREADY-RECORDED",
                               f"maintainer_approval.formal_freeze already records "
                               f"{owner.get('formal_freeze')!r}; readiness only has meaning before the "
                               "freeze act, so the records must be reconciled rather than re-verdicted"))
    for line in inputs.review_record.splitlines():
        match = REVIEW_ROW.match(line.strip())
        if not match or not match.group(2).rstrip().endswith("|"):
            continue
        cells = cells_after(line, match)
        if len(cells) >= 4 and cells[-1].casefold().startswith("open"):
            finding = cells[2]
            unresolved.append(match.group(1).upper())
            open_items.append(item(match.group(1).upper(),
                                   f"architecture review finding is {cells[-1]}: {finding}"))
    return field("INDEPENDENT_REVIEW", "Independent human review is recorded and findings closed",
                 sources, open_items,
                 {"maintainer_approval": {key: owner.get(key) for key in
                                          ("decision_class", "status", "formal_approval",
                                           "independent_review", "formal_requirements_signature",
                                           "formal_freeze", "product_acceptance")},
                  "unresolved_findings": unresolved,
                  "reviewed_commit": owner.get("reviewed_commit"),
                  "source_commit": head_commit(inputs.root)})


def register_state(inputs: Inputs) -> dict:
    """REGISTER: a frozen baseline carries baselined obligations, not draft rows."""
    sources = {REQUIREMENTS_CSV}
    open_items, draft = [], []
    for row in inputs.requirements:
        identifier = row.get("ID", "")
        status = (row.get("Status") or "").strip()
        if status != BASELINED_STATUS:
            draft.append(identifier)
            open_items.append(item(identifier, f"register row status is {status or 'absent'}; the "
                                   "obligation cannot be frozen while it is not BASELINED"))
    return field("REGISTER", "Controlled register rows are baselined", sources, open_items,
                 {"rows": len(inputs.requirements), "draft": len(draft), "draft_ids": draft,
                  "evidence_states": sorted({(row.get("Evidence") or "").strip()
                                             for row in inputs.requirements}),
                  "note": "Evidence NOT RUN is permitted: freeze preserves allocated verification "
                          "obligations, it does not require them to have passed "
                          "(requirements-freeze-direction rules)."})


FIELD_FUNCTIONS = (approval_state, binding_state, signers_state, publication_state, snapshot_state,
                   direction_state, gates_state, change_request_state, allocation_state,
                   clause_state, semantic_state, independent_state, register_state)


def evaluate(root=ROOT) -> dict:
    """Every readiness field recomputed from this tree, with open items named by ID."""
    root = Path(root)
    inputs = Inputs(root)
    fields = [function(inputs) for function in FIELD_FUNCTIONS]
    open_items = [{"field": entry["id"], "id": row["id"], "detail": row["detail"]}
                  for entry in fields for row in entry["open_items"]]
    ready = not open_items
    return {
        "schema": REPORT_SCHEMA,
        "source_commit": head_commit(root),
        "verdict": "READY" if ready else "NOT_READY",
        "freeze": "READY" if ready else "HOLD",
        "fields": fields,
        "counts": {"fields": len(fields),
                   "fields_satisfied": sum(1 for entry in fields if entry["satisfied"]),
                   "fields_open": sum(1 for entry in fields if not entry["satisfied"]),
                   "open_items": len(open_items)},
        "open_items": open_items,
        "acceptance": "NOT RUN",
        "meaning": ("Requirements freeze readiness recomputed from the checked-out governance and "
                    "register artifacts. NOT_READY names the exact open items; it is a measurement, "
                    "not a failure to produce one. READY authorizes nothing by itself: it says only "
                    "that every recorded gate, digest and review queue this tool can see is closed."),
        "not_evidence_of": ["product acceptance", "implementation completion", "physical qualification",
                            "certification", "an executed signature or freeze tag"],
    }


def markdown(report: dict) -> str:
    """Step-summary form of the same verdict; adds no claim the report does not make."""
    lines = [f"## Requirements freeze readiness: {report['verdict']}", "",
             f"Revision `{report['source_commit']}`: fields satisfied "
             f"{report['counts']['fields_satisfied']}/{report['counts']['fields']}, open items "
             f"{report['counts']['open_items']}", ""]
    for entry in report["fields"]:
        state = "satisfied" if entry["satisfied"] else f"**OPEN** ({len(entry['open_items'])} item(s))"
        lines.append(f"- **{entry['id']}**: {entry['title']} - {state}")
        for row in entry["open_items"][:MAX_ITEMS_PER_FIELD]:
            lines.append(f"  - `{row['id']}`: {row['detail']}")
        if len(entry["open_items"]) > MAX_ITEMS_PER_FIELD:
            lines.append(f"  - ... and {len(entry['open_items']) - MAX_ITEMS_PER_FIELD} more in the "
                         "JSON report")
    lines += ["", "Freeze readiness is not product acceptance, independent approval or certification.",
              f"Product acceptance: {report['acceptance']}.", ""]
    return "\n".join(lines)


def render(report: dict, stream=None) -> None:
    """Human-readable open items, bounded per field; the JSON report is exhaustive.

    The stream is resolved per call so a caller (or a test) can redirect output.
    """
    for entry in report["fields"]:
        for row in entry["open_items"][:MAX_ITEMS_PER_FIELD]:
            emit(f"OPEN [{entry['id']}] {row['id']}: {row['detail']}", stream)
        if len(entry["open_items"]) > MAX_ITEMS_PER_FIELD:
            emit(f"OPEN [{entry['id']}] ... and {len(entry['open_items']) - MAX_ITEMS_PER_FIELD} more "
                 "named in the JSON report", stream)
    summary = {key: report[key] for key in ("schema", "source_commit", "verdict", "freeze", "counts",
                                            "acceptance")}
    summary["fields"] = {entry["id"]: ("SATISFIED" if entry["satisfied"]
                                       else f"OPEN:{len(entry['open_items'])}")
                         for entry in report["fields"]}
    emit(json.dumps(summary, sort_keys=True), stream)


def write_out(root: Path, path: Path, report: dict) -> Path:
    """Machine-readable report; --out stays under build/ like every other pipeline report."""
    destination = Path(path)
    destination = (Path(root) / destination).resolve() if not destination.is_absolute() \
        else destination.resolve()
    build = (Path(root) / "build").resolve()
    if not destination.is_relative_to(build):
        raise Refused(f"--out must be under build/, got {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes((json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
                            + "\n").encode("utf-8"))
    return destination


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Recompute requirements freeze readiness from live repository artifacts.")
    parser.add_argument("--out", type=Path, help="write the full JSON report under build/")
    parser.add_argument("--summary", type=Path, help="write the Markdown step summary here")
    parser.add_argument("--quiet", action="store_true", help="suppress the per-item OPEN lines")
    args = parser.parse_args(argv)
    try:
        report = evaluate(ROOT)
        path = write_out(ROOT, args.out, report) if args.out else None
        if args.summary:
            destination = Path(args.summary)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(markdown(report), encoding="utf-8")
    except Refused as error:
        emit(f"REFUSED: {error}", sys.stderr)
        emit("REFUSED: a controlled input is absent or malformed, so no readiness verdict was "
             "measured. This is not a NOT-READY finding.", sys.stderr)
        return 2
    if not args.quiet:
        render(report)
    if path is not None:
        emit(f"REPORT: {rel(ROOT, path)}")
    counts = report["counts"]
    tail = (f"{counts['fields_satisfied']}/{counts['fields']} fields satisfied at "
            f"{report['source_commit'][:12]}")
    if report["verdict"] == "READY":
        emit(f"READY: requirements freeze readiness - {tail}, no open items. READY authorizes "
             "nothing by itself: it is not approval, independent review or product acceptance.")
        return 0
    emit(f"NOT_READY: requirements freeze readiness - {tail}, {counts['open_items']} open item(s) "
         f"across {counts['fields_open']} field(s). Every open item is named by ID above. Product "
         "acceptance: NOT RUN.", sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
