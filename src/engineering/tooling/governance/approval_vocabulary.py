"""Reject one status word that means two different things in two controlled records.

REQ-REV-000004: `docs/architecture/5.0.0/baseline.json` recorded the owner's
2026-12-08 direction as `maintainer_approval.status = "APPROVED"` with the
statement "Nothing is draft. I reviewed everything and APPROVED", while the
controlled `docs/requirements/5.0.0/approval.json` of the same revision said
`status = "PENDING"`, `signer = null` and `signature = null`, and every one of
the 380 register rows still read `Status = DRAFT` / `Evidence = NOT RUN`. Both
records used the token `APPROVED`; only one of them could mean a signed baseline.

The owner's direction is genuine evidence and stays on the record verbatim. What
must not survive is the shared vocabulary. `docs/governance/*.json` already name
that act `OWNER_DIRECTION_CONFIRMED`, and `docs/verify_requirements_5.py` already
confines a formal approval to `PENDING` or `APPROVED`. This gate uses those two
established sets instead of inventing a third dialect:

    decision_class = OWNER_DIRECTION   -> status in the owner-direction set
    decision_class = FORMAL_APPROVAL   -> status in the formal approval set

and it refuses any pairing where the architecture baseline implies a formal
approval that the controlled record does not carry, or where a signed control
record has no matching baseline state. An unmapped token is a refusal, not a
default, because a gate that tolerates unknown words approves whatever they say.

Nothing here approves anything. It only makes the two records say the same thing
about what has and has not happened.

Run:  python -m engineering governance approval-vocabulary
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
from pathlib import Path

APPROVAL = Path("docs/requirements/5.0.0/approval.json")
BASELINE_RECORD = Path("docs/architecture/5.0.0/baseline.json")

# The formal domain. verify_requirements_5.py accepts exactly these two and
# raises "unknown approval status" for anything else.
FORMAL_APPROVAL_STATES = ("PENDING", "APPROVED")

# The owner-direction domain, taken from the status token the governance records
# under docs/governance/ already use for an owner decision. WITHDRAWN is the
# counterpart a direction needs when it is later rescinded; no record uses it yet.
OWNER_DIRECTION_STATES = ("OWNER_DIRECTION_CONFIRMED", "OWNER_DIRECTION_WITHDRAWN")

# The act vocabulary baseline_approval.py and baseline.json already report with.
ACT_STATES = ("RECORDED", "NOT RECORDED", "NOT RUN", "PASS", "FAIL")

DECISION_CLASS_VOCABULARY = {
    "OWNER_DIRECTION": OWNER_DIRECTION_STATES,
    "FORMAL_APPROVAL": FORMAL_APPROVAL_STATES,
}

# Acts that a formal approval alone can move off their unrecorded state.
FORMAL_ACTS = ("formal_requirements_signature", "independent_review", "formal_freeze")


def load(root, relative):
    return json.loads((Path(root) / relative).read_text(encoding="utf-8"))


def signed(approval):
    """True only when the controlled record claims a signature and carries one."""
    decision = approval.get("decision", {})
    return decision.get("status") == "APPROVED" and isinstance(approval.get("signature"), str)


def unrecorded(value):
    """Whether a baseline act still says it has not happened."""
    return value is None or value is False or value in {"NOT RECORDED", "NOT RUN"}


def contradictions(baseline, approval):
    """Return every disagreement between the two records; empty means consistent."""
    errors = []
    owner = baseline.get("maintainer_approval")
    requirements = baseline.get("requirements_baseline", {})
    decision = approval.get("decision", {})
    if owner is None:
        return ["baseline.json: maintainer_approval block is absent"]

    # 1. Every governed token must belong to a defined set. An unmapped token is
    #    refused so a new word cannot silently read as assent.
    declared_class = owner.get("decision_class")
    if declared_class not in DECISION_CLASS_VOCABULARY:
        errors.append(f"maintainer_approval.decision_class: unmapped decision class {declared_class!r}"
                      f"; expected one of {', '.join(sorted(DECISION_CLASS_VOCABULARY))}")
    status = owner.get("status")
    if declared_class in DECISION_CLASS_VOCABULARY:
        allowed = DECISION_CLASS_VOCABULARY[declared_class]
        if status not in allowed:
            errors.append(f"maintainer_approval.status: {status!r} is not in the {declared_class}"
                          f" vocabulary ({', '.join(allowed)})")
    elif status not in {state for states in DECISION_CLASS_VOCABULARY.values() for state in states}:
        errors.append(f"maintainer_approval.status: unmapped status token {status!r}")
    formal_state = owner.get("formal_approval")
    if formal_state is not None and formal_state not in FORMAL_APPROVAL_STATES:
        errors.append(f"maintainer_approval.formal_approval: unmapped formal state {formal_state!r}"
                      f"; expected one of {', '.join(FORMAL_APPROVAL_STATES)}")
    for act in FORMAL_ACTS + ("product_acceptance",):
        value = owner.get(act)
        if act == "formal_freeze":
            if not unrecorded(value) and not isinstance(value, str):
                errors.append(f"maintainer_approval.formal_freeze: {value!r} is neither a tag nor an act state")
        elif value not in ACT_STATES:
            errors.append(f"maintainer_approval.{act}: unmapped act state {value!r}")

    # 2. The owner's direction is evidence. Retiring the shared word must not
    #    become a way to lose the decision, so an owner-direction record that
    #    claims a decision has to keep what it decided, who said so and when.
    if declared_class == "OWNER_DIRECTION" and status == "OWNER_DIRECTION_CONFIRMED":
        for field in ("statement", "authority", "decision_date", "reviewed_commit"):
            if not (isinstance(owner.get(field), str) and owner[field].strip()):
                errors.append(f"maintainer_approval.{field}: an owner direction must stay recorded"
                              " with what was decided, by whom and when")

    # 3. The baseline must not imply a formal approval the control record lacks.
    #    A FORMAL_APPROVAL class only names the vocabulary; the claim is the token.
    approval_status = decision.get("status")
    control_signed = signed(approval)
    claims_formal = status == "APPROVED"
    if claims_formal and approval_status != "APPROVED":
        errors.append(f"maintainer_approval: baseline records {status!r} as a formal approval while the"
                      f" controlled approval.json status is {approval_status!r}")
    if claims_formal and status == "APPROVED" and not control_signed:
        errors.append("maintainer_approval: baseline claims an approved formal decision but"
                      " approval.json carries no signer signature")
    if formal_state is not None and formal_state != approval_status:
        errors.append(f"maintainer_approval.formal_approval: {formal_state!r} contradicts the controlled"
                      f" approval.json status {approval_status!r}")
    for act in FORMAL_ACTS:
        value = owner.get(act)
        if approval_status != "APPROVED" and not unrecorded(value):
            errors.append(f"maintainer_approval.{act}: {value!r} claims a completed formal act while the"
                          f" controlled approval is {approval_status!r}")
    if requirements.get("approval_decision") != approval_status:
        errors.append(f"requirements_baseline.approval_decision: {requirements.get('approval_decision')!r}"
                      f" differs from the controlled approval.json status {approval_status!r}")
    if owner.get("product_acceptance") != decision.get("acceptance_evidence"):
        errors.append("maintainer_approval.product_acceptance differs from the controlled acceptance"
                      " evidence state")

    if approval_status == "APPROVED" and not isinstance(approval.get("signature"), str):
        errors.append("signature: approval.json records APPROVED without carrying its signature")

    # 4. The reverse direction: a signed control record with a baseline that has
    #    not caught up is just as contradictory as an unsigned one claiming assent.
    if control_signed:
        if unrecorded(owner.get("formal_requirements_signature")):
            errors.append(f"maintainer_approval.formal_requirements_signature:"
                          f" {owner.get('formal_requirements_signature')!r} does not match the signed"
                          " approval.json; a signature recorded there needs its baseline state")
        if requirements.get("tag") is None or requirements.get("tag_commit") is None:
            errors.append("requirements_baseline.tag: approval.json is signed but the baseline names no"
                          " frozen revision, so the signed bytes are not pinned")
    return errors


def inspect(root):
    """Read the two controlled records and report their disagreements."""
    root = Path(root)
    return contradictions(load(root, BASELINE_RECORD), load(root, APPROVAL))


def describe():
    lines = ["# Approval vocabulary", ""]
    for decision_class, states in DECISION_CLASS_VOCABULARY.items():
        lines.append(f"- `{decision_class}`: {', '.join(f'`{state}`' for state in states)}")
    lines += [f"- Formal acts: {', '.join(f'`{state}`' for state in ACT_STATES)}", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Assert the baseline approval state never contradicts"
                                                 " the controlled requirements approval state.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[4])
    parser.add_argument("--describe", action="store_true", help="print the vocabulary and exit")
    args = parser.parse_args(argv)
    if args.describe:
        print(describe())
        return 0
    try:
        errors = inspect(args.root)
    except (OSError, ValueError, KeyError) as error:
        # A gate that cannot read the records has not established anything.
        print(f"REJECTED: cannot inspect the approval records: {error}")
        return 2
    for message in errors:
        print(message)
    if errors:
        print(f"REJECTED: {len(errors)} approval-state contradiction(s) between "
              f"{BASELINE_RECORD} and {APPROVAL}")
        return 1
    print(f"PASS: {BASELINE_RECORD} and {APPROVAL} agree; the owner direction and the formal"
          " approval are recorded as distinct acts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
