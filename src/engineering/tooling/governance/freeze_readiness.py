"""Evaluate the recorded prerequisites for a requirements/architecture freeze.

G7-06 (2026-12-17 requirement and traceability deep audit, register E): the estate had
no automated freeze-readiness gate. The freeze prerequisites were stated in prose and in
three controlled records, but nothing computed them, so "is this baseline freezable?"
could only be answered by reading files by hand, and a reader could answer it wrongly.

This module is a **report gate**, not an approval mechanism. It reads the controlled
records, derives the state of every freeze prerequisite from them, prints the derivation,
and exits non-zero while any prerequisite is unmet (fail-closed). It writes nothing to any
controlled path, changes no status, grants no approval and records no signature: the
approval, independent-review, freeze, acceptance and conformance states are §30 owner-only
states and stay owner-only here. The only output it will write is an optional report under
``build/``.

The prerequisites, each tied to the artifact that actually carries it:

``requirements-approval``
    ``docs/requirements/5.0.0/approval.json`` -- ``decision.status`` must be ``APPROVED``
    and the record must carry a signature. ``PENDING`` is unmet, not "almost there".
``formal-acts``
    ``docs/architecture/5.0.0/baseline.json`` -- ``formal_requirements_signature``,
    ``independent_review`` and ``formal_freeze`` must each move off their unrecorded state,
    and a frozen revision must be pinned by ``requirements_baseline.tag``/``tag_commit``.
``product-acceptance``
    Both records -- acceptance must be evidenced, not ``NOT RUN``.
``conformance-level``
    ``baseline.json`` -- the recorded conformance level must advance past ``C0``.
``freeze-gate-register``
    ``docs/governance/requirements-freeze-direction-2026-12-12.json`` --
    ``freeze_readiness`` must not be ``HOLD`` and every gate ``F01``..``F12`` must read
    ``MET`` or ``CLOSED``. ``OPEN``, ``PARTIAL`` and ``NOT VERIFIED`` are unmet.
``evidence-executed``
    ``docs/requirements/5.0.0/requirements.csv`` -- the number of register rows whose
    ``Evidence`` column still says ``NOT RUN`` must be zero. This is the count that makes
    the difference between an approved baseline and an accepted product visible.
``approval-vocabulary``
    The two controlled records must not contradict each other (the
    ``approval-vocabulary`` gate). A freeze cannot be decided from records that disagree
    about whether anything was approved.

At the revision this gate was written, every prerequisite above is unmet and the tool
exits 1 by design. That is the correct verdict, not a failure of the tool: the tree is at
conformance ``C0`` with approval ``PENDING``. Because a permanently red job in the
consolidated main run would train reviewers to ignore it, this gate is wired as a
dispatch-only selection, not as an unconditional main-push hard fail; see
``.github/workflows/verify-offline-review-gates.yml``.

Run:  python -m engineering governance freeze-readiness
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import sys

from engineering.tooling.governance.approval_vocabulary import (
    FORMAL_ACTS,
    load as load_json_record,
    unrecorded,
)
from engineering.tooling.governance import approval_vocabulary

REPO_ROOT = Path(__file__).resolve().parents[4]
APPROVAL_REL = Path("docs/requirements/5.0.0/approval.json")
REQUIREMENTS_REL = Path("docs/requirements/5.0.0/requirements.csv")
BASELINE_REL = Path("docs/architecture/5.0.0/baseline.json")
DIRECTION_REL = Path("docs/governance/requirements-freeze-direction-2026-12-12.json")

GATE_ID = "G7-06"
# States that close a freeze gate in the direction register's own vocabulary.
GATE_CLOSED_STATES = ("MET", "CLOSED")
# A freeze is not a draft decision: the approval record has to say APPROVED.
APPROVED_STATE = "APPROVED"
NOT_RUN_STATE = "NOT RUN"
HOLD_STATE = "HOLD"
BASE_CONFORMANCE = "C0"
# Acts the direction register itself declares unrecorded at the frozen baseline.
OWNER_ONLY_STATES = ("status", "signer", "signature")


@dataclass(frozen=True)
class Prerequisite:
    """One derived freeze prerequisite and the evidence it was derived from."""

    name: str
    source: str
    state: str
    met: bool
    detail: str

    def to_dict(self):
        return {"name": self.name, "source": self.source, "state": self.state,
                "met": self.met, "detail": self.detail}


def read_register(path):
    """The requirements register rows, with the columns the gate depends on."""
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, strict=True)
        fields = reader.fieldnames or []
        if "Status" not in fields or "Evidence" not in fields:
            raise ValueError(f"{path}: register has no Status/Evidence column")
        return list(reader)


def approval_prerequisites(approval):
    """Approval status, signature presence and acceptance evidence."""
    decision = approval.get("decision", {})
    result = []

    status = decision.get("status")
    signature = approval.get("signature")
    signer = decision.get("signer")
    signed = status == APPROVED_STATE and isinstance(signature, str) and signature.strip() \
        and isinstance(signer, str) and signer.strip()
    result.append(Prerequisite(
        "requirements-approval", APPROVAL_REL.as_posix(),
        f"status={status!r} signer={'recorded' if signer else 'null'}"
        f" signature={'present' if isinstance(signature, str) else 'null'}",
        signed,
        "A freeze needs the controlled approval record to read APPROVED and to carry the"
        " signer's signature; an owner direction is a decision class, not a signature."))

    acceptance = decision.get("acceptance_evidence")
    result.append(Prerequisite(
        "product-acceptance", APPROVAL_REL.as_posix(), f"acceptance_evidence={acceptance!r}",
        acceptance is not None and acceptance != NOT_RUN_STATE,
        "Acceptance evidence must be recorded; NOT RUN means no accepted product exists"
        " to freeze."))
    return result


def baseline_prerequisites(baseline):
    """The formal acts, the frozen revision pin and the conformance level."""
    owner = baseline.get("maintainer_approval", {})
    requirements = baseline.get("requirements_baseline", {})
    result = []
    for act in FORMAL_ACTS:
        value = owner.get(act)
        result.append(Prerequisite(
            f"formal-act:{act}", BASELINE_REL.as_posix(), f"{act}={value!r}", not unrecorded(value),
            "The architecture baseline records this formal act as not having happened; a"
            " freeze is the act that would change it, and it is owner-only."))

    tag, tag_commit = requirements.get("tag"), requirements.get("tag_commit")
    frozen = isinstance(tag, str) and tag.strip() and isinstance(tag_commit, str) and tag_commit.strip()
    result.append(Prerequisite(
        "frozen-revision-pin", BASELINE_REL.as_posix(),
        f"tag={tag!r} tag_commit={'recorded' if tag_commit else 'null'}", frozen,
        "A freeze pins exact bytes: the baseline must name the frozen revision and its commit."))

    conformance = owner.get("conformance")
    result.append(Prerequisite(
        "conformance-level", BASELINE_REL.as_posix(), f"conformance={conformance!r}",
        conformance is not None and conformance != BASE_CONFORMANCE,
        f"Conformance {BASE_CONFORMANCE} is the pre-measurement level; a freeze is not taken"
        " at it."))

    formal_state = owner.get("formal_approval")
    result.append(Prerequisite(
        "formal-approval-state", BASELINE_REL.as_posix(), f"formal_approval={formal_state!r}",
        formal_state == APPROVED_STATE,
        "The baseline's own formal approval field must read APPROVED, not PENDING."))
    return result


def direction_prerequisites(direction):
    """The freeze-readiness verdict and every gate in the direction register."""
    result = []
    readiness = direction.get("freeze_readiness")
    result.append(Prerequisite(
        "freeze-readiness-verdict", DIRECTION_REL.as_posix(), f"freeze_readiness={readiness!r}",
        readiness is not None and readiness != HOLD_STATE,
        f"{HOLD_STATE} is the recorded owner verdict; anything else must come from the"
        " register, not from this tool."))

    gates = direction.get("gates", [])
    if not gates:
        raise ValueError(f"{DIRECTION_REL}: no freeze gates recorded")
    open_gates = [f"{gate.get('id')}={gate.get('state')!r}" for gate in gates
                  if gate.get("state") not in GATE_CLOSED_STATES]
    result.append(Prerequisite(
        "freeze-gate-register", DIRECTION_REL.as_posix(),
        f"{len(gates) - len(open_gates)}/{len(gates)} gate(s) closed"
        + (f"; unmet: {', '.join(open_gates)}" if open_gates else ""),
        not open_gates,
        "Every gate in the freeze direction register must close with recorded evidence"
        " before a freeze is taken."))
    return result


def evidence_prerequisites(root):
    """The NOT RUN evidence count over the controlled requirements register."""
    rows = read_register(Path(root) / REQUIREMENTS_REL)
    not_run = sum(1 for row in rows if (row.get("Evidence") or "").strip() == NOT_RUN_STATE)
    draft = sum(1 for row in rows if (row.get("Status") or "").strip() == "DRAFT")
    result = [Prerequisite(
        "evidence-executed", REQUIREMENTS_REL.as_posix(),
        f"{len(rows)} row(s); Evidence NOT RUN={not_run}; Status DRAFT={draft}", not_run == 0,
        "Register rows whose evidence is NOT RUN have no executed verification; the count"
        " must reach zero before the baseline can be frozen.")]
    if draft:
        result.append(Prerequisite(
            "register-status-finalised", REQUIREMENTS_REL.as_posix(), f"Status DRAFT={draft}",
            draft == 0,
            "Rows still marked DRAFT are not yet final, so a freeze would freeze a draft."))
    return result


def vocabulary_prerequisite(root):
    """The two controlled records must agree about what has and has not been approved."""
    contradictions = approval_vocabulary.inspect(root)
    return Prerequisite(
        "approval-vocabulary", BASELINE_REL.as_posix() + " + " + APPROVAL_REL.as_posix(),
        f"{len(contradictions)} contradiction(s)", not contradictions,
        "A freeze cannot be decided from records that disagree on the approval state.")


def evaluate(root=REPO_ROOT):
    """Every freeze prerequisite, derived from the controlled records under ``root``.

    Raises the underlying read/parse error when a controlled record is missing or
    malformed: a gate that cannot read the records has established nothing.
    """
    root = Path(root)
    direction = load_json_record(root, DIRECTION_REL)
    prerequisites = []
    prerequisites += direction_prerequisites(direction)
    prerequisites += approval_prerequisites(load_json_record(root, APPROVAL_REL))
    prerequisites += baseline_prerequisites(load_json_record(root, BASELINE_REL))
    prerequisites += evidence_prerequisites(root)
    prerequisites.append(vocabulary_prerequisite(root))
    return prerequisites


def verdict(prerequisites):
    """The derived freeze readiness of the tree: READY only when nothing is unmet."""
    unmet = [item for item in prerequisites if not item.met]
    return {"freeze_readiness": "READY" if not unmet else "NOT READY",
            "prerequisites_total": len(prerequisites),
            "prerequisites_met": len(prerequisites) - len(unmet),
            "unmet": [item.name for item in unmet]}


def render_text(prerequisites):
    lines = [f"# Freeze readiness ({GATE_ID})", ""]
    for item in prerequisites:
        lines.append(f"[{'MET  ' if item.met else 'UNMET'}] {item.name}"
                     f"  ({item.source})\n         state: {item.state}"
                     f"\n         why:   {item.detail}")
    outcome = verdict(prerequisites)
    lines += ["", f"freeze_readiness: {outcome['freeze_readiness']}",
              f"prerequisites: {outcome['prerequisites_met']}/{outcome['prerequisites_total']} met"]
    if outcome["unmet"]:
        lines.append("unmet: " + ", ".join(outcome["unmet"]))
    lines.append("")
    lines.append("This gate reports only. Approval, independent review, formal freeze, product"
                 "\nacceptance and conformance are owner-only states and are not changed here.")
    return "\n".join(lines)


def build_report(prerequisites):
    outcome = verdict(prerequisites)
    return {"schema": "zarc.freeze-readiness-report/1", "gate": GATE_ID,
            "sources": [APPROVAL_REL.as_posix(), BASELINE_REL.as_posix(), DIRECTION_REL.as_posix(),
                        REQUIREMENTS_REL.as_posix()],
            "changes_no_status": True, "prerequisites": [p.to_dict() for p in prerequisites],
            **outcome}


def render_json(prerequisites):
    return json.dumps(build_report(prerequisites), indent=2) + "\n"


def write_report(path, text, root=REPO_ROOT):
    """Write the report under ``build/`` only; controlled records are never touched."""
    path = Path(path).resolve()
    boundary = Path(root).resolve() / "build"
    if path != boundary and boundary not in path.parents:
        raise ValueError("report must be written under build/")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Report the freeze prerequisites recorded in the controlled artifacts and"
                    " fail while any of them is unmet. Changes no status.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT,
                        help="checkout to evaluate (default: this repository)")
    parser.add_argument("--json", action="store_true", help="emit the machine-readable report")
    parser.add_argument("--out", type=Path, help="also write the report under build/")
    args = parser.parse_args(argv)
    try:
        prerequisites = evaluate(args.root)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        # Unreadable controlled records cannot establish readiness, so they refuse loudly.
        print(f"REJECTED: cannot evaluate the freeze prerequisites: {error}")
        return 2
    text = render_json(prerequisites) if args.json else render_text(prerequisites)
    print(text)
    if args.out is not None:
        payload = text if text.endswith("\n") else text + "\n"
        try:
            write_report(args.out, payload, args.root)
        except ValueError as error:
            print(f"REJECTED: {error}")
            return 2
    outcome = verdict(prerequisites)
    if outcome["unmet"]:
        print(f"NOT READY: {len(outcome['unmet'])}/{outcome['prerequisites_total']} freeze"
              " prerequisite(s) unmet (" + ", ".join(outcome["unmet"]) + "); no status was"
              " changed.", file=sys.stderr)
        return 1
    print("PASS: every recorded freeze prerequisite is met; the freeze decision itself"
          " remains owner-only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
