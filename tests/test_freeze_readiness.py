"""The freeze-readiness gate reports from the controlled records and fails while unmet.

G7-06. Each negative case mutates exactly one controlled field so a gate that only prints
the happy path fails loudly here, and one test asserts the gate writes nothing: a
freeze-readiness reporter that can move a status is not a reporter.
"""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.catalog import TOOLS
from engineering.tooling.governance import freeze_readiness
from engineering.tooling.governance.freeze_readiness import (
    APPROVAL_REL,
    BASELINE_REL,
    DIRECTION_REL,
    REQUIREMENTS_REL,
    evaluate,
    main,
    render_json,
    verdict,
)

ROOT = Path(__file__).resolve().parents[1]


def approval_document(status="APPROVED", signature="sig", signer="owner@example.invalid",
                      acceptance="RECORDED", approved_at="2026-12-17T00:00:00+00:00"):
    return {"decision": {"acceptance_evidence": acceptance,
                         "approval_scope": "Frozen requirements baseline.",
                         "approved_at": approved_at,
                         "artifact_sha256": {"software-requirements.docx": "d" * 64},
                         "baseline": "requirements-v5.0.0-1.0.0",
                         "change_request": None,
                         "manifest_sha256": "7" * 64,
                         "selected_scope": "all",
                         "signer": signer,
                         "status": status},
            "signature": signature}


def baseline_document(tag="requirements-v5.0.0-1.0.0", tag_commit="a" * 40,
                      conformance="C1", formal_approval="APPROVED",
                      acceptance="RECORDED", **overrides):
    owner = {"decision_class": "FORMAL_APPROVAL", "status": formal_approval,
             "formal_approval": formal_approval,
             "formal_requirements_signature": "RECORDED",
             "independent_review": "RECORDED", "formal_freeze": "RECORDED",
             "product_acceptance": acceptance, "conformance": conformance}
    owner.update(overrides)
    return {"schema": "zarc.architecture-baseline/1",
            "architecture_baseline": "5.0.0-1.0.0",
            "requirements_baseline": {"version": "5.0.0-1.0.0", "tag": tag,
                                      "tag_commit": tag_commit,
                                      "approval_decision": formal_approval,
                                      "acceptance_evidence": acceptance,
                                      "counts": {"requirements": 2}},
            "recorded_commit": "b" * 40, "maintainer_approval": owner}


def direction_document(readiness="READY", states=None, **overrides):
    gates = [{"id": f"F{index:02d}", "gate": f"gate {index}",
              "state": (states or {}).get(f"F{index:02d}", "MET"), "next": "none"}
             for index in range(1, 13)]
    document = {"schema": "zarc.requirements-freeze-direction/1",
                "freeze_readiness": readiness, "gates": gates, "observed": {}}
    document.update(overrides)
    return document


def register_rows(not_run=0, status="APPROVED"):
    header = "ID,Parent,Scope,Gate,Owner,Profile,Applicability,Claim_scope,Requirement," \
             "Acceptance,Verification_method,Stakeholder_needs,Status,Evidence"
    lines = [header]
    for index in range(2):
        evidence = "NOT RUN" if index < not_run else "EXECUTED"
        lines.append(f"ZARC-X-{index:03d},,SYS,,O,,ALL,,"
                     f"requirement {index},acceptance {index},TEST,,{status},{evidence}")
    return "\n".join(lines) + "\n"


def build_tree(root, approval=None, baseline=None, direction=None, rows=None):
    """Write a minimal synthetic checkout carrying the four controlled records."""
    root = Path(root)
    for relative, payload in ((APPROVAL_REL, approval or approval_document()),
                              (BASELINE_REL, baseline or baseline_document()),
                              (DIRECTION_REL, direction or direction_document())):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    register = root / REQUIREMENTS_REL
    register.parent.mkdir(parents=True, exist_ok=True)
    register.write_text(rows if rows is not None else register_rows(), encoding="utf-8",
                        newline="\n")
    return root


def snapshot(root):
    """Digest of every file under the fixture tree; proves the gate is read-only."""
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob("*")) if path.is_file()}


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class FreezeReadinessTests(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name)
        self.addCleanup(self._temporary.cleanup)

    # ---------- the happy path is the only zero exit ----------

    def test_all_prerequisites_met_exits_zero(self):
        build_tree(self.root)
        code, out, _ = run(["--root", str(self.root)])
        self.assertEqual(code, 0, out)
        self.assertIn("PASS", out)
        self.assertNotIn("UNMET", out)

    def test_ready_fixture_reports_every_prerequisite(self):
        build_tree(self.root)
        prerequisites = evaluate(self.root)
        outcome = verdict(prerequisites)
        self.assertEqual(outcome["freeze_readiness"], "READY")
        self.assertEqual(outcome["unmet"], [])
        # Two freeze gates + approval + acceptance + three formal acts + revision pin
        # + conformance + evidence count + the vocabulary agreement check.
        self.assertEqual(outcome["prerequisites_total"], 12)
        self.assertEqual(outcome["prerequisites_met"], 12)

    def test_json_report_is_machine_readable(self):
        build_tree(self.root)
        report = json.loads(render_json(evaluate(self.root)))
        self.assertEqual(report["schema"], "zarc.freeze-readiness-report/1")
        self.assertTrue(report["changes_no_status"])
        self.assertEqual(report["freeze_readiness"], "READY")
        self.assertEqual(len(report["prerequisites"]), 12)
        for entry in report["prerequisites"]:
            self.assertEqual(set(entry), {"name", "source", "state", "met", "detail"})

    # ---------- one mutated controlled field flips one prerequisite ----------

    def test_pending_approval_is_unmet(self):
        build_tree(self.root, approval=approval_document(status="PENDING", signature=None,
                                                        signer=None, approved_at=None))
        code, _, err = run(["--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("requirements-approval", err)

    def test_approved_record_without_a_signature_is_unmet(self):
        # A status token alone is not a freeze; the signature has to exist.
        build_tree(self.root, approval=approval_document(signature=None))
        names = {item.name for item in evaluate(self.root) if not item.met}
        self.assertIn("requirements-approval", names)

    def test_independent_review_not_recorded_is_unmet(self):
        build_tree(self.root, baseline=baseline_document(independent_review="NOT RECORDED"))
        code, _, err = run(["--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("formal-act:independent_review", err)

    def test_missing_frozen_revision_pin_is_unmet(self):
        build_tree(self.root, baseline=baseline_document(tag=None, tag_commit=None))
        names = {item.name for item in evaluate(self.root) if not item.met}
        self.assertIn("frozen-revision-pin", names)

    def test_conformance_c0_is_unmet(self):
        build_tree(self.root, baseline=baseline_document(conformance="C0"))
        names = {item.name for item in evaluate(self.root) if not item.met}
        self.assertIn("conformance-level", names)

    def test_hold_verdict_is_unmet(self):
        build_tree(self.root, direction=direction_document(readiness="HOLD"))
        code, _, err = run(["--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("freeze-readiness-verdict", err)

    def test_single_open_gate_keeps_the_register_unmet(self):
        build_tree(self.root, direction=direction_document(states={"F07": "PARTIAL"}))
        code, out, err = run(["--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("freeze-gate-register", err)
        # The report names the gate and its recorded state rather than a bare total.
        self.assertIn("F07='PARTIAL'", out)
        self.assertIn("11/12 gate(s) closed", out)

    def test_not_run_evidence_is_counted(self):
        build_tree(self.root, rows=register_rows(not_run=1))
        item = next(p for p in evaluate(self.root) if p.name == "evidence-executed")
        self.assertFalse(item.met)
        self.assertIn("Evidence NOT RUN=1", item.state)

    def test_draft_register_rows_are_reported_separately(self):
        build_tree(self.root, rows=register_rows(status="DRAFT"))
        names = {item.name for item in evaluate(self.root) if not item.met}
        self.assertIn("register-status-finalised", names)

    def test_contradicting_records_are_unmet(self):
        # APPROVED in approval.json with a baseline that still says PENDING: the gate
        # refuses rather than freezing from disagreeing records.
        build_tree(self.root, baseline=baseline_document(formal_approval="PENDING",
                                                        acceptance="NOT RUN"))
        names = {item.name for item in evaluate(self.root) if not item.met}
        self.assertIn("approval-vocabulary", names)

    # ---------- fail-closed behaviour on unreadable inputs ----------

    def test_missing_controlled_record_refuses_with_two(self):
        build_tree(self.root)
        (self.root / DIRECTION_REL).unlink()
        code, out, _ = run(["--root", str(self.root)])
        self.assertEqual(code, 2)
        self.assertIn("REJECTED", out)

    def test_malformed_register_refuses_with_two(self):
        build_tree(self.root, rows="ID,Requirement\nZARC-X-000,x\n")
        code, out, _ = run(["--root", str(self.root)])
        self.assertEqual(code, 2)
        self.assertIn("Status/Evidence", out)

    def test_empty_gate_register_refuses(self):
        build_tree(self.root, direction={"schema": "zarc.requirements-freeze-direction/1",
                                        "freeze_readiness": "READY", "gates": []})
        code, out, _ = run(["--root", str(self.root)])
        self.assertEqual(code, 2, out)

    # ---------- the gate is a reporter, not a decision maker ----------

    def test_evaluation_writes_nothing(self):
        build_tree(self.root)
        before = snapshot(self.root)
        run(["--root", str(self.root)])
        run(["--root", str(self.root), "--json"])
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual([p.name for p in self.root.rglob("*") if p.is_dir()
                          and p.name == "build"], [])

    def test_report_output_is_confined_to_build(self):
        build_tree(self.root)
        before = snapshot(self.root)
        escaped = self.root / "docs" / "requirements" / "5.0.0" / "approval.json"
        code, out, _ = run(["--root", str(self.root), "--out", str(escaped)])
        self.assertEqual(code, 2, out)
        self.assertIn("under build/", out)
        # The refusal happens before any write, so the controlled record is untouched.
        self.assertEqual(snapshot(self.root), before)

    def test_report_written_under_build(self):
        build_tree(self.root)
        code, out, _ = run(["--root", str(self.root), "--json",
                            "--out", str(self.root / "build" / "freeze-readiness.json")])
        self.assertEqual(code, 0, out)
        written = json.loads((self.root / "build" / "freeze-readiness.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(written["freeze_readiness"], "READY")
        # The controlled records themselves are untouched by writing a report.
        self.assertIn(APPROVAL_REL.as_posix(), snapshot(self.root))

    # ---------- the live tree ----------

    def test_live_checkout_reports_not_ready_and_exits_nonzero(self):
        # At conformance C0 with approval PENDING the honest verdict is NOT READY.
        code, out, err = run(["--root", str(ROOT)])
        self.assertEqual(code, 1)
        self.assertIn("NOT READY", err)
        report = json.loads(run(["--root", str(ROOT), "--json"])[1])
        self.assertEqual(report["freeze_readiness"], "NOT READY")
        unmet = set(report["unmet"])
        for expected in ("requirements-approval", "formal-act:independent_review",
                        "formal-act:formal_freeze", "freeze-gate-register",
                        "conformance-level", "evidence-executed"):
            self.assertIn(expected, unmet)
        evidence = next(p for p in report["prerequisites"] if p["name"] == "evidence-executed")
        self.assertIn("Evidence NOT RUN=380", evidence["state"])

    def test_live_checkout_is_not_touched_by_the_gate(self):
        watched = [ROOT / APPROVAL_REL, ROOT / BASELINE_REL, ROOT / DIRECTION_REL,
                   ROOT / REQUIREMENTS_REL]
        before = [path.read_bytes() for path in watched]
        run(["--root", str(ROOT)])
        self.assertEqual(before, [path.read_bytes() for path in watched])

    def test_registered_in_the_tooling_catalog(self):
        tool = TOOLS["freeze_readiness"]
        self.assertEqual(tool.domain, "governance")
        self.assertEqual(tool.module, "engineering.tooling.governance.freeze_readiness")
        self.assertTrue(tool.executable)

    def test_module_docstring_declares_it_changes_no_status(self):
        self.assertIn("changes no status", freeze_readiness.__doc__.lower())


if __name__ == "__main__":
    unittest.main()
