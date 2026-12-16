"""The baseline must never imply a formal approval the control record withholds.

REQ-REV-000004. Each negative case here mutates one controlled field, so a gate
that merely prints the happy path fails loudly: an approval-vocabulary check
whose negative cases pass is not a gate.
"""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.governance.approval_vocabulary import (
    APPROVAL,
    BASELINE_RECORD,
    DECISION_CLASS_VOCABULARY,
    FORMAL_APPROVAL_STATES,
    OWNER_DIRECTION_STATES,
    contradictions,
    inspect,
    main,
)
from engineering.tooling.governance.baseline_approval import canonical

ROOT = Path(__file__).resolve().parents[1]
STATEMENT = "Nothing is draft. I reviewed everything and APPROVED"


def approval(status="PENDING", signature=None, signer=None, approved_at=None, tag=None):
    return {"decision": {"acceptance_evidence": "NOT RUN",
                         "approval_scope": "Requirements-only terminology revision; product acceptance NOT RUN.",
                         "approved_at": approved_at,
                         "artifact_sha256": {"software-requirements.docx": "d" * 64},
                         "baseline": "requirements-v5.0.0-terminology-draft.1",
                         "change_request": "https://github.com/zarc-labs/ZARC/issues/345",
                         "manifest_sha256": "7" * 64,
                         "selected_scope": None,
                         "signer": signer,
                         "status": status},
            "signature": signature}


def baseline(formal_approval="PENDING", decision_class="OWNER_DIRECTION",
             status="OWNER_DIRECTION_CONFIRMED", approval_decision="PENDING",
             tag=None, **owner_overrides):
    owner = {"decision_class": decision_class,
             "status": status,
             "formal_approval": formal_approval,
             "decision_date": "2026-12-08",
             "authority": "Project owner (user-declared maintainer decision)",
             "statement": STATEMENT,
             "reviewed_commit": "7" * 40,
             "reviewed_tree": "2" * 40,
             "requirements_manifest_sha256": "7" * 64,
             "scope": ["Active SRS 5.0.0 terminology revision"],
             "formal_requirements_signature": "NOT RECORDED",
             "independent_review": "NOT RECORDED",
             "formal_freeze": "NOT RECORDED",
             "product_acceptance": "NOT RUN",
             "conformance": "C0"}
    owner.update(owner_overrides)
    return {"schema": 1,
            "architecture_baseline": "5.0.0-draft.1",
            "requirements_baseline": {"version": "5.0.0-terminology-draft.1",
                                      "tag": tag,
                                      "tag_commit": None if tag is None else "b" * 40,
                                      "approval_decision": approval_decision,
                                      "acceptance_evidence": "NOT RUN",
                                      "approved_at": None,
                                      "approval_signer": None},
            "artifact_sha256": {"docs/requirements/5.0.0/manifest.json": "7" * 64},
            "maintainer_approval": owner}


def signed_approval():
    """A controlled record that genuinely carries a signer signature."""
    decision = approval("APPROVED", signer="owner", approved_at="2026-12-20T00:00:00Z")["decision"]
    decision["selected_scope"] = "SRS 5.0.0"
    return {"decision": decision, "signature": "-----BEGIN SSH SIGNATURE-----\nabc\n"}


def signed_baseline():
    return baseline(formal_approval="APPROVED", approval_decision="APPROVED",
                    tag="requirements-v5.0.0-terminology-draft.1",
                    formal_requirements_signature="RECORDED",
                    formal_freeze="requirements-v5.0.0-terminology-draft.1")


def tree(records):
    """A synthetic controlled snapshot holding the two records as written."""
    directory = tempfile.TemporaryDirectory()
    path = Path(directory.name)
    for relative, record in records.items():
        target = path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(record), encoding="utf-8")
    return directory, path


class ApprovalVocabularyTests(unittest.TestCase):
    def test_the_controlled_records_are_consistent(self):
        self.assertEqual(inspect(ROOT), [])
        self.assertEqual(main(["--root", str(ROOT)]), 0)

    def test_the_two_domains_share_no_token(self):
        # The conflation is only fixed if the vocabularies are disjoint; a shared
        # word would let the same record mean two things again.
        self.assertEqual(set(FORMAL_APPROVAL_STATES), {"PENDING", "APPROVED"})
        self.assertFalse(set(OWNER_DIRECTION_STATES) & set(FORMAL_APPROVAL_STATES))
        self.assertEqual(set(DECISION_CLASS_VOCABULARY), {"OWNER_DIRECTION", "FORMAL_APPROVAL"})

    def test_the_owner_direction_stays_recorded_verbatim(self):
        # Disambiguating the vocabulary must not become a way to lose the decision.
        owner = json.loads((ROOT / BASELINE_RECORD).read_text(encoding="utf-8"))["maintainer_approval"]
        self.assertEqual(owner["statement"], STATEMENT)
        self.assertEqual(owner["status"], "OWNER_DIRECTION_CONFIRMED")
        self.assertEqual(owner["decision_class"], "OWNER_DIRECTION")
        self.assertEqual(owner["decision_date"], "2026-12-08")
        self.assertRegex(owner["reviewed_commit"], r"^[0-9a-f]{40}$")

    def test_the_controlled_approval_remains_unsigned(self):
        record = json.loads((ROOT / APPROVAL).read_text(encoding="utf-8"))
        self.assertEqual(record["decision"]["status"], "PENDING")
        self.assertIsNone(record["signature"])
        self.assertIsNone(record["decision"]["signer"])

    # --- negative cases -----------------------------------------------------

    def test_a_baseline_claiming_formal_approval_while_pending_is_rejected(self):
        # The audited state itself: the old field semantics put the formal token
        # "APPROVED" beside a controlled record that says PENDING.
        errors = contradictions(baseline(status="APPROVED"), approval())
        self.assertTrue(any("formal approval" in error and "PENDING" in error for error in errors), errors)
        self.assertTrue(any("no signer signature" in error for error in errors), errors)
        for decision_class in ("OWNER_DIRECTION", "FORMAL_APPROVAL"):
            with self.subTest(decision_class=decision_class):
                self.assertTrue(contradictions(
                    baseline(decision_class=decision_class, status="APPROVED"), approval()))

    def test_a_formal_class_record_without_a_signed_control_record_is_rejected(self):
        # A FORMAL_APPROVAL class names the vocabulary, not the outcome: pending is
        # honest, but claiming APPROVED without the control record is not.
        self.assertEqual(contradictions(
            baseline(decision_class="FORMAL_APPROVAL", status="PENDING"), approval()), [])
        errors = contradictions(
            baseline(decision_class="FORMAL_APPROVAL", status="APPROVED", formal_approval="APPROVED",
                     approval_decision="APPROVED"),
            approval("APPROVED", signature=None, signer="owner", approved_at="2026-12-20T00:00:00Z"))
        self.assertTrue(any("no signer signature" in error for error in errors), errors)
        self.assertTrue(any("without carrying its signature" in error for error in errors), errors)

    def test_a_signed_approval_with_no_matching_baseline_state_is_rejected(self):
        # The reverse contradiction: the control record is signed, the baseline
        # still reports the act as unrecorded and names no frozen revision.
        errors = contradictions(baseline(), signed_approval())
        self.assertTrue(any("formal_requirements_signature" in error for error in errors), errors)
        self.assertTrue(any("does not match the signed" in error for error in errors), errors)
        self.assertTrue(any("names no" in error for error in errors), errors)
        directory, path = tree({APPROVAL: signed_approval(), BASELINE_RECORD: baseline()})
        self.addCleanup(directory.cleanup)
        self.assertEqual(main(["--root", str(path)]), 1)

    def test_an_unmapped_status_token_is_rejected(self):
        for status in ("RATIFIED", "SIGNED", "approved", ""):
            with self.subTest(status=status):
                errors = contradictions(baseline(status=status), approval())
                self.assertTrue(any("not in the OWNER_DIRECTION vocabulary" in error for error in errors),
                                errors)

    def test_an_unmapped_decision_class_or_formal_state_is_rejected(self):
        errors = contradictions(baseline(decision_class="SIGNED_OFF", status="RATIFIED"), approval())
        self.assertTrue(any("unmapped decision class" in error for error in errors), errors)
        self.assertTrue(any("unmapped status token" in error for error in errors), errors)
        errors = contradictions(baseline(formal_approval="MOSTLY"), approval())
        self.assertTrue(any("unmapped formal state" in error for error in errors), errors)

    def test_an_unmapped_act_state_is_rejected(self):
        errors = contradictions(baseline(independent_review="DONE"), approval())
        self.assertTrue(any("independent_review: unmapped act state" in error for error in errors), errors)

    def test_a_completed_formal_act_while_the_approval_is_pending_is_rejected(self):
        for act in ("formal_requirements_signature", "independent_review", "formal_freeze"):
            with self.subTest(act=act):
                errors = contradictions(baseline(**{act: "RECORDED"}), approval())
                self.assertTrue(any(act in error and "claims a completed formal act" in error
                                    for error in errors), errors)

    def test_requirements_approval_decision_drift_is_rejected(self):
        errors = contradictions(baseline(approval_decision="APPROVED"), approval())
        self.assertTrue(any("differs from the controlled approval.json status" in error for error in errors),
                        errors)

    def test_a_missing_owner_record_is_rejected(self):
        record = baseline()
        del record["maintainer_approval"]
        self.assertEqual(contradictions(record, approval()),
                         ["baseline.json: maintainer_approval block is absent"])

    def test_deleting_the_owner_evidence_is_rejected(self):
        for field in ("statement", "authority", "decision_date", "reviewed_commit"):
            with self.subTest(field=field):
                errors = contradictions(baseline(**{field: ""}), approval())
                self.assertTrue(any(field in error and "must stay recorded" in error for error in errors),
                                errors)

    # --- the gate is not a blanket "must stay pending" rule -----------------

    def test_a_consistently_approved_pair_is_accepted(self):
        record = signed_approval()
        self.assertEqual(contradictions(signed_baseline(), record), [])

    def test_a_signature_absent_from_an_approved_record_is_rejected(self):
        record = signed_approval()
        record["signature"] = None
        self.assertTrue(any("without carrying its signature" in error
                            for error in contradictions(signed_baseline(), record)))

    def test_the_tree_is_read_not_assumed(self):
        directory, path = tree({APPROVAL: approval(), BASELINE_RECORD: baseline()})
        self.addCleanup(directory.cleanup)
        self.assertEqual(inspect(path), [])
        self.assertEqual(main(["--root", str(path)]), 0)
        (path / BASELINE_RECORD).write_text(json.dumps(baseline(status="APPROVED")), encoding="utf-8")
        self.assertEqual(main(["--root", str(path)]), 1)

    def test_a_tree_without_the_records_fails_closed(self):
        with tempfile.TemporaryDirectory() as name:
            self.assertEqual(main(["--root", name]), 2)

    def test_describe_prints_the_defined_vocabulary(self):
        self.assertEqual(main(["--describe"]), 0)

    def test_the_canonical_decision_bytes_are_untouched(self):
        # The gate reads the control record; it must not be able to alter what a
        # signature would cover.
        record = approval()
        self.assertIn(b'"status":"PENDING"', canonical(record["decision"]))


if __name__ == "__main__":
    unittest.main()
