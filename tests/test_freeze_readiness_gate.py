# SPDX-License-Identifier: Apache-2.0
"""Freeze-readiness gate regressions on synthetic trees.

The gate's whole claim is that it computes readiness from artifacts instead of
trusting a hand record, so each test builds a complete synthetic tree whose recorded
digests genuinely reproduce, opens exactly one readiness hole in it, and requires the
gate to name that hole and nothing else. A tampered tree the gate calls READY is not
a gate, and a hole it reports as something else is a false alarm.
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha1, sha256
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from engineering.tooling.pipeline import verify_freeze_readiness as gate

BASELINE = "requirements-v5.0.0-draft.9"
REQ_DIR = "docs/requirements/5.0.0"
REVIEW_DIR = "docs/architecture/5.0.0/review"
CR_DOC = "docs/governance/cr-001-scope-direction.json"
ARTIFACT = "software-requirements.pdf"
CONTROLLED = (f"{REQ_DIR}/requirements.csv", f"{REQ_DIR}/clauses.csv",
              f"{REQ_DIR}/trace.csv", f"{REQ_DIR}/{ARTIFACT}")
SNAPSHOT_PATH = "docs/governance/audit-snapshots/2026-12-13-requirements-freeze-readiness.json"
DIRECTION_PATH = "docs/governance/requirements-freeze-direction-2026-12-12.json"
BASELINE_PATH = "docs/architecture/5.0.0/baseline.json"
REVIEW_RECORD_PATH = "docs/architecture/5.0.0/review-record.md"
CHANGE_REQUEST_PATH = "docs/architecture/5.0.0/24-change-requests.md"
FIELD_IDS = ("APPROVAL", "BINDING", "SIGNERS", "PUBLICATION", "SNAPSHOT", "DIRECTION", "GATES",
             "CHANGE_REQUESTS", "ALLOCATION_REVIEW", "CLAUSE_REVIEW", "SEMANTIC_REVIEW",
             "INDEPENDENT_REVIEW", "REGISTER")


def review_basis(scope: str, requirement: str, acceptance: str) -> str:
    """The canonicalization the gate must bind a review to, restated here independently."""
    return sha256("\0".join((scope, requirement, acceptance)).encode("utf-8")).hexdigest()


def git_blob(data: bytes) -> str:
    return sha1(b"blob %d\0" % len(data) + data).hexdigest()


def spec() -> dict:
    """A synthetic tree in which every freeze-readiness field genuinely passes."""
    return {
        "requirements": [
            {"ID": "ZARC-SAF-001", "Status": "BASELINED", "Evidence": "NOT RUN",
             "Scope": "H0", "Requirement": "ZARC shall refuse an uncertified profile.",
             "Acceptance": "Refuse the profile and record the reason."},
            {"ID": "ZARC-VER-002", "Status": "BASELINED", "Evidence": "NOT RUN",
             "Scope": "H1", "Requirement": "ZARC shall record the verified configuration.",
             "Acceptance": "Report the configuration identity and the verdict."},
        ],
        "clauses": [{"Clause_ID": "ZARC-SAF-001.1", "Parent_ID": "ZARC-SAF-001"}],
        "trace": [{"Requirement_ID": "ZARC-SAF-001", "Verification_ID": "V-1"},
                  {"Requirement_ID": "ZARC-VER-002", "Verification_ID": "V-2"}],
        "artifact": b"%PDF-1.4 synthetic\n",
        "allocation": [{"Requirement_ID": "ZARC-SAF-001", "Winning_Rule_ID": "R-077",
                        "Review_Disposition": "ACCEPTED_AS_ALLOCATED", "Reviewer": "Q Owner",
                        "Review_Date": "2026-12-17"}],
        "clause_reviews": [{"Clause_ID": "ZARC-SAF-001.1", "Review_Status": "OWNER_DISPOSED"}],
        "semantic_reviews": [{"Requirement_ID": "ZARC-SAF-001", "Review_Status": "OWNER_DISPOSED"},
                             {"Requirement_ID": "ZARC-VER-002", "Review_Status": "OWNER_DISPOSED"}],
        "approval": {"status": "APPROVED", "signer": "owner@example.invalid",
                     "approved_at": "2026-12-17T09:00:00Z", "selected_scope": "Requirements 5.0.0",
                     "signature": "-----BEGIN SSH SIGNATURE-----\nsynthetic\n-----END SSH SIGNATURE-----\n"},
        "owner": {"decision_class": "FORMAL_APPROVAL", "status": "APPROVED",
                  "independent_review": "RECORDED", "formal_requirements_signature": "RECORDED",
                  "formal_freeze": "NOT RECORDED", "product_acceptance": "NOT RUN"},
        "review_record": ["| RF-001 | S6 Verification | Major | Stale wording | ARC-008 | Reworded | Fixed |",
                          "| RF-002 | S4 Safety | Blocker | Missing clause | ARC-012 | Added | Fixed |"],
        "direction": {"status": "OWNER_DIRECTION_CONFIRMED", "freeze_readiness": "READY",
                      "acceptance": "NOT RUN",
                      "gates": [{"id": "F01", "gate": "Individual semantic review", "state": "CLOSED",
                                 "next": "none"},
                                {"id": "F12", "gate": "Authenticated owner approval", "state": "SATISFIED",
                                 "next": "none"}]},
        "crs": {"CR-001": {"disposition": "ACCEPTED", "published": "Accepted"}},
        "signers": [f"owner namespaces=\"{gate.APPROVAL_NAMESPACE}\" ssh-ed25519 AAAA"],
        "snapshot": {"semantic_review": "COMPLETED", "publication_sha256": None, "basis": "0" * 40},
    }


def csv_bytes(rows: list[dict]) -> bytes:
    header = ",".join(rows[0])
    body = "\n".join(",".join(str(row[column]) for column in rows[0]) for row in rows)
    return f"{header}\n{body}\n".encode("utf-8")


def render(tree: dict) -> dict[str, bytes]:
    """Materialize the synthetic tree, deriving every recorded digest from its own bytes.

    Deriving here is the point: a test that only overwrote a recorded string would prove
    the gate can read it, not that the gate can recompute it.
    """
    by_id = {row["ID"]: row for row in tree["requirements"]}
    files = {
        f"{REQ_DIR}/requirements.csv": csv_bytes(tree["requirements"]),
        f"{REQ_DIR}/clauses.csv": csv_bytes(tree["clauses"]),
        f"{REQ_DIR}/trace.csv": csv_bytes(tree["trace"]),
        f"{REQ_DIR}/{ARTIFACT}": tree["artifact"],
        f"{REVIEW_DIR}/requirements-a.csv": csv_bytes([
            {"Requirement_ID": row["Requirement_ID"], "Review_Status": row["Review_Status"],
             "Reviewed_Basis": row.get("Reviewed_Basis") or review_basis(
                 *(by_id[row["Requirement_ID"]][key] for key in
                   ("Scope", "Requirement", "Acceptance")))}
            for row in tree["semantic_reviews"]]),
        f"{REVIEW_DIR}/allocation-review.csv": csv_bytes(tree["allocation"]),
        f"{REVIEW_DIR}/clause-review.csv": csv_bytes(tree["clause_reviews"]),
        REVIEW_RECORD_PATH: ("\n".join(tree["review_record"]) + "\n").encode("utf-8"),
        CHANGE_REQUEST_PATH: ("\n".join(
            f"| {identifier} | Ambiguity | ZARC-SAF-001 | detail | ARC-012 | impact | remedy | board "
            f"| {tree['crs'][identifier]['published']} |"
            for identifier in sorted(tree["crs"])) + "\n").encode("utf-8"),
        CR_DOC: json.dumps({"schema": "zarc.change-request-direction/1",
                            "formal_change_request_disposition": tree["crs"]["CR-001"]["disposition"],
                            "status": "OWNER_DIRECTION_CONFIRMED"}, indent=2).encode("utf-8"),
    }
    blobs = {path: git_blob(data) for path, data in sorted(files.items()) if path.startswith(REQ_DIR)}
    manifest = {"schema": 2, "baseline": BASELINE,
                "counts": {"requirements": len(tree["requirements"]), "clauses": len(tree["clauses"]),
                           "trace_rows": len(tree["trace"])},
                "controlled_file_git_blobs": blobs,
                "artifact_sha256": {ARTIFACT: sha256(tree["artifact"]).hexdigest()}}
    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")
    decision = dict(tree["approval"], baseline=BASELINE,
                    manifest_sha256=sha256(manifest_bytes).hexdigest(),
                    artifact_sha256=manifest["artifact_sha256"], acceptance_evidence="NOT RUN")
    signature = decision.pop("signature") if "signature" in tree["approval"] else None
    approval_bytes = json.dumps({"decision": decision, "signature": signature}, indent=2).encode("utf-8")
    baseline_document = {"schema": "zarc.architecture-baseline/1",
                         "maintainer_approval": dict(
                             tree["owner"], requirements_manifest_sha256=sha256(manifest_bytes).hexdigest(),
                             reviewed_commit="1" * 40)}
    publication = sha256()
    for path in sorted(blobs):
        publication.update(path.encode("ascii") + b"\0")
        publication.update(files[path])
    status_counts: dict[str, int] = {}
    for row in tree["requirements"]:
        status_counts[row["Status"]] = status_counts.get(row["Status"], 0) + 1
    files[f"{REQ_DIR}/manifest.json"] = manifest_bytes
    files[f"{REQ_DIR}/approval.json"] = approval_bytes
    files[BASELINE_PATH] = json.dumps(baseline_document, indent=2).encode("utf-8")
    files[DIRECTION_PATH] = json.dumps(dict({"schema": gate.DIRECTION_SCHEMA}, **tree["direction"]),
                                       indent=2).encode("utf-8")
    files[SNAPSHOT_PATH] = json.dumps({
        "schema": gate.SNAPSHOT_SCHEMA, "basis": tree["snapshot"]["basis"],
        "manifest_blob": git_blob(manifest_bytes), "approval_blob": git_blob(approval_bytes),
        "pins": [{"path": path, "expected": blobs[path], "actual": blobs[path]} for path in sorted(blobs)],
        "counts": {"requirements": len(tree["requirements"]), "clauses": len(tree["clauses"]),
                   "trace": len(tree["trace"])},
        "status_counts": status_counts, "publication_sha256": tree["snapshot"]["publication_sha256"]
        or publication.hexdigest(), "semantic_review": tree["snapshot"]["semantic_review"]},
        indent=2).encode("utf-8")
    if tree["signers"] is not None:
        files[f"{gate.SIGNERS_DIR.as_posix()}/{BASELINE}"] = "\n".join(tree["signers"]).encode("utf-8")
    return files


def materialize(files: dict[str, bytes]) -> Path:
    root = Path(tempfile.mkdtemp(prefix="zarc-freeze-gate-"))
    for relative, data in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return root


class FreezeReadinessGateTests(unittest.TestCase):
    """One open hole per negative test; the gate must name that hole and stop there."""

    def build(self, mutate=None) -> Path:
        tree = spec()
        if mutate is not None:
            mutate(tree)
        return materialize(render(tree))

    def evaluate(self, mutate=None) -> dict:
        return gate.evaluate(self.build(mutate))

    def evaluate_from(self, files: dict[str, bytes]) -> dict:
        return gate.evaluate(materialize(files))

    def report(self) -> dict:
        return self.evaluate()

    def fields(self, report: dict) -> dict[str, dict]:
        return {entry["id"]: entry for entry in report["fields"]}

    def opened(self, report: dict) -> list[tuple[str, str]]:
        return [(row["field"], row["id"]) for row in report["open_items"]]

    def assert_only_open(self, report: dict, field_id: str, item_id: str) -> None:
        """The mutation must open exactly the named item: no collateral damage, no silence."""
        self.assertEqual(report["verdict"], "NOT_READY")
        self.assertEqual(report["freeze"], "HOLD")
        self.assertEqual(self.opened(report), [(field_id, item_id)],
                         f"expected only {field_id}/{item_id} to be open")
        self.assertFalse(self.fields(report)[field_id]["satisfied"])

    def stale_manifest(self, mutate) -> dict[str, bytes]:
        """Make one value recorded inside manifest.json false, leaving its bindings valid.

        Editing the manifest changes its own hash, so the approval and architecture
        records are re-bound to the edited bytes; otherwise the test would only prove
        that a digest chain breaks, not that this specific record is checked.
        """
        files = render(spec())
        manifest = json.loads(files[f"{REQ_DIR}/manifest.json"])
        mutate(manifest)
        files[f"{REQ_DIR}/manifest.json"] = json.dumps(manifest, indent=2).encode("utf-8")
        bound = sha256(files[f"{REQ_DIR}/manifest.json"]).hexdigest()
        approval = json.loads(files[f"{REQ_DIR}/approval.json"])
        approval["decision"]["manifest_sha256"] = bound
        files[f"{REQ_DIR}/approval.json"] = json.dumps(approval, indent=2).encode("utf-8")
        architecture = json.loads(files[BASELINE_PATH])
        architecture["maintainer_approval"]["requirements_manifest_sha256"] = bound
        files[BASELINE_PATH] = json.dumps(architecture, indent=2).encode("utf-8")
        return files

    # --- the ready tree -------------------------------------------------------

    def test_a_genuinely_closed_tree_is_ready(self):
        report = self.report()
        self.assertEqual(report["verdict"], "READY")
        self.assertEqual(report["freeze"], "READY")
        self.assertEqual(report["counts"]["open_items"], 0)
        self.assertEqual(report["counts"]["fields_satisfied"], report["counts"]["fields"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        for entry in report["fields"]:
            self.assertTrue(entry["satisfied"], entry["id"])

    def test_thirteen_independent_fields_are_computed_in_order(self):
        report = self.report()
        self.assertEqual(tuple(entry["id"] for entry in report["fields"]), FIELD_IDS)
        self.assertEqual(report["counts"]["fields"], len(FIELD_IDS))

    def test_the_report_is_machine_readable_and_names_only_checkout_relative_paths(self):
        report = self.report()
        json.dumps(report)
        root = self.build()
        for entry in report["fields"]:
            self.assertTrue(entry["sources"], entry["id"])
            self.assertEqual(entry["sources"], sorted(set(entry["sources"])), entry["id"])
            for source in entry["sources"]:
                self.assertFalse(Path(source).is_absolute(), source)
                self.assertNotIn("\\", source, source)
                self.assertTrue((root / source).is_file(), f"{entry['id']}: {source}")
        self.assertIn("product acceptance", report["not_evidence_of"])
        self.assertIn("an executed signature", " ".join(report["not_evidence_of"]))

    def test_every_field_cites_the_artifact_it_recomputed(self):
        fields = self.fields(self.report())
        self.assertEqual(fields["APPROVAL"]["sources"], [gate.APPROVAL.as_posix()])
        self.assertIn(gate.MANIFEST.as_posix(), fields["PUBLICATION"]["sources"])
        self.assertIn(SNAPSHOT_PATH, fields["SNAPSHOT"]["sources"])
        self.assertIn(DIRECTION_PATH, fields["GATES"]["sources"])
        self.assertIn(CR_DOC, fields["CHANGE_REQUESTS"]["sources"])
        self.assertIn(f"{REVIEW_DIR}/requirements-a.csv", fields["SEMANTIC_REVIEW"]["sources"])
        self.assertIn(f"{gate.SIGNERS_DIR.as_posix()}/{BASELINE}", fields["SIGNERS"]["sources"])

    def test_metrics_quote_recorded_values_beside_recomputed_ones(self):
        fields = self.fields(self.report())
        gates = fields["GATES"]["metrics"]
        self.assertEqual(gates["gates"], 2)
        self.assertEqual(gates["open_gates"], [])
        self.assertEqual(gates["recorded_states"], {"F01": "CLOSED", "F12": "SATISFIED"})
        self.assertEqual(fields["REGISTER"]["metrics"]["draft"], 0)
        self.assertEqual(fields["PUBLICATION"]["metrics"]["controlled_files"], len(CONTROLLED))

    # --- publication digest recomputation ------------------------------------

    def test_publication_digest_is_recomputed_from_the_published_bytes(self):
        fields = self.fields(self.report())
        computed = fields["PUBLICATION"]["metrics"]["publication_sha256_computed"]
        self.assertRegex(computed, r"^[0-9a-f]{64}$")
        self.assertEqual(computed, fields["PUBLICATION"]["metrics"]["publication_sha256_recorded"])

    def test_publication_digest_is_the_input_identity_of_every_controlled_file(self):
        accumulator = sha256()
        files = render(spec())
        for path in sorted(CONTROLLED):
            accumulator.update(path.encode("ascii") + b"\0")
            accumulator.update(files[path])
        computed = self.fields(self.report())["PUBLICATION"]["metrics"]["publication_sha256_computed"]
        self.assertEqual(computed, accumulator.hexdigest())

    def test_the_recomputed_digest_moves_when_published_bytes_move(self):
        before = self.fields(self.report())["PUBLICATION"]["metrics"]["publication_sha256_computed"]

        def mutate(tree):
            tree["artifact"] = b"%PDF-1.4 replacement issue\n"

        report = self.evaluate(mutate)
        after = self.fields(report)["PUBLICATION"]["metrics"]["publication_sha256_computed"]
        self.assertNotEqual(before, after)
        # The fixture derives every record, so a coherent re-publication stays READY:
        # the digest is not a fixed constant the gate was told about.
        self.assertEqual(report["verdict"], "READY")

    def test_a_stale_recorded_publication_digest_is_a_mismatch(self):
        def mutate(tree):
            tree["snapshot"]["publication_sha256"] = "f" * 64
        self.assert_only_open(self.evaluate(mutate), "PUBLICATION", "PUBLICATION-MISMATCH")

    def test_an_unrecomputed_publication_digest_is_open_and_quotes_the_computed_one(self):
        def mutate(tree):
            tree["snapshot"]["publication_sha256"] = "NOT INDEPENDENTLY RECOMPUTED"
        report = self.evaluate(mutate)
        self.assert_only_open(report, "PUBLICATION", "PUBLICATION-RECORDED")
        detail = self.fields(report)["PUBLICATION"]["open_items"][0]["detail"]
        self.assertRegex(detail, r"recompute to [0-9a-f]{64}")
        self.assertIn(report["fields"][3]["metrics"]["publication_sha256_computed"], detail)

    def test_a_controlled_file_the_manifest_does_not_describe_is_caught_three_ways(self):
        files = render(spec())
        path = f"{REQ_DIR}/clauses.csv"
        files[path] = b"Clause_ID,Parent_ID\nZARC-SAF-001.2,ZARC-SAF-001\n"
        report = self.evaluate_from(files)
        self.assertEqual(sorted(self.opened(report)), sorted([
            ("PUBLICATION", f"PUBLICATION-BLOB-{path}"),
            ("PUBLICATION", "PUBLICATION-MISMATCH"),
            ("SNAPSHOT", f"SNAPSHOT-PIN-{path}")]))

    def test_a_manifest_blob_that_does_not_reproduce_is_open(self):
        def mutate(manifest):
            manifest["controlled_file_git_blobs"][f"{REQ_DIR}/clauses.csv"] = "0" * 40
        report = self.evaluate_from(self.stale_manifest(mutate))
        self.assert_only_open(report, "PUBLICATION", f"PUBLICATION-BLOB-{REQ_DIR}/clauses.csv")
        self.assertEqual(self.fields(report)["PUBLICATION"]["metrics"]["blob_drift"],
                         [f"{REQ_DIR}/clauses.csv"])

    def test_a_manifest_artifact_digest_that_does_not_reproduce_is_open(self):
        def mutate(manifest):
            manifest["artifact_sha256"][ARTIFACT] = "0" * 64
        self.assert_only_open(self.evaluate_from(self.stale_manifest(mutate)),
                              "PUBLICATION", f"PUBLICATION-ARTIFACT-{ARTIFACT}")

    def test_manifest_counts_that_disagree_with_the_register_are_open(self):
        def mutate(manifest):
            manifest["counts"]["requirements"] = 3
        self.assert_only_open(self.evaluate_from(self.stale_manifest(mutate)),
                              "PUBLICATION", "PUBLICATION-COUNTS-requirements")

    def test_a_declared_controlled_file_that_is_absent_is_open(self):
        def mutate(manifest):
            manifest["controlled_file_git_blobs"][f"{REQ_DIR}/missing.csv"] = "0" * 40
        self.assert_only_open(self.evaluate_from(self.stale_manifest(mutate)),
                              "PUBLICATION", f"PUBLICATION-ABSENT-{REQ_DIR}/missing.csv")

    def test_a_manifest_declaring_no_controlled_files_is_open(self):
        def mutate(manifest):
            manifest["controlled_file_git_blobs"] = {}
        self.assert_only_open(self.evaluate_from(self.stale_manifest(mutate)),
                              "PUBLICATION", "PUBLICATION-EMPTY")

    # --- approval binding ------------------------------------------------------

    def republish(self, files: dict[str, bytes], path: str, data: bytes) -> dict[str, bytes]:
        """Rewrite one controlled file and regenerate only the manifest that describes it."""
        files[path] = data
        blobs = {name: git_blob(bytes_) for name, bytes_ in sorted(files.items())
                 if name in set(CONTROLLED)}
        manifest = json.loads(files[f"{REQ_DIR}/manifest.json"])
        manifest["controlled_file_git_blobs"] = blobs
        files[f"{REQ_DIR}/manifest.json"] = json.dumps(manifest, indent=2).encode("utf-8")
        return files

    def test_a_register_republished_after_the_approval_is_caught(self):
        """The signed approval and the freeze record must point at these exact bytes."""
        files = self.republish(render(spec()), f"{REQ_DIR}/requirements.csv",
                               csv_bytes(spec()["requirements"])
                               + b"ZARC-ADD-003,BASELINED,NOT RUN,H1,Added later,Record it.\n")
        report = self.evaluate_from(files)
        self.assertEqual(report["verdict"], "NOT_READY")
        for pair in (("BINDING", "BINDING-MANIFEST"), ("BINDING", "BINDING-BASELINE"),
                     ("SNAPSHOT", f"SNAPSHOT-PIN-{REQ_DIR}/requirements.csv"),
                     ("PUBLICATION", "PUBLICATION-MISMATCH"),
                     ("SEMANTIC_REVIEW", "ZARC-ADD-003")):
            self.assertIn(pair, self.opened(report))

    def test_a_approval_binding_that_does_not_reproduce_is_open(self):
        files = render(spec())
        approval = json.loads(files[f"{REQ_DIR}/approval.json"])
        approval["decision"]["manifest_sha256"] = "0" * 64
        files[f"{REQ_DIR}/approval.json"] = json.dumps(approval, indent=2).encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "BINDING", "BINDING-MANIFEST")

    def test_an_artifact_binding_that_does_not_reproduce_is_open(self):
        files = render(spec())
        approval = json.loads(files[f"{REQ_DIR}/approval.json"])
        approval["decision"]["artifact_sha256"][ARTIFACT] = "0" * 64
        files[f"{REQ_DIR}/approval.json"] = json.dumps(approval, indent=2).encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "BINDING", f"BINDING-ARTIFACT-{ARTIFACT}")

    def test_an_architecture_record_stale_against_the_manifest_is_open(self):
        files = render(spec())
        architecture = json.loads(files[BASELINE_PATH])
        architecture["maintainer_approval"]["requirements_manifest_sha256"] = "0" * 64
        files[BASELINE_PATH] = json.dumps(architecture, indent=2).encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "BINDING", "BINDING-BASELINE")

    # --- approval state -------------------------------------------------------

    def test_pending_approval_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["approval"].update({"status": "PENDING"})),
                              "APPROVAL", "APPROVAL-STATUS")

    def test_an_owner_direction_word_is_not_an_approval(self):
        report = self.evaluate(lambda tree: tree["approval"].update(
            {"status": "OWNER_DIRECTION_CONFIRMED"}))
        self.assert_only_open(report, "APPROVAL", "APPROVAL-STATUS")
        self.assertIn("not an approval", self.fields(report)["APPROVAL"]["open_items"][0]["detail"])

    def test_an_approved_record_without_a_signer_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["approval"].update({"signer": None})),
                              "APPROVAL", "APPROVAL-SIGNER")

    def test_an_approved_record_without_an_instant_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["approval"].update({"approved_at": ""})),
                              "APPROVAL", "APPROVAL-APPROVED_AT")

    def test_an_approved_record_without_selected_scope_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["approval"].update(
            {"selected_scope": None})), "APPROVAL", "APPROVAL-SELECTED_SCOPE")

    def test_an_unsigned_approval_claim_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["approval"].update({"signature": None})),
                              "APPROVAL", "APPROVAL-SIGNATURE")

    def test_a_signature_block_that_is_not_ssh_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["approval"].update(
            {"signature": "-----BEGIN PGP SIGNATURE-----\n"})), "APPROVAL", "APPROVAL-SIGNATURE")

    def test_a_decision_block_that_is_absent_is_refused_not_not_ready(self):
        files = render(spec())
        files[f"{REQ_DIR}/approval.json"] = json.dumps({"signature": None}).encode("utf-8")
        with self.assertRaisesRegex(gate.Refused, "no decision block"):
            self.evaluate_from(files)

    # --- signer authorization -------------------------------------------------

    def test_missing_revision_specific_signer_file_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree.update({"signers": None})),
                              "SIGNERS", "SIGNERS-ABSENT")

    def test_signer_principal_in_another_namespace_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree.update(
            {"signers": ['owner namespaces="zarc-something-else" ssh-ed25519 AAAA']})),
            "SIGNERS", "SIGNERS-NAMESPACE")

    def test_signer_file_with_no_principal_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree.update({"signers": ["# comment only"]})),
                              "SIGNERS", "SIGNERS-EMPTY")

    def test_a_signer_file_for_another_revision_is_not_authorization(self):
        """Authorization is per revision, so a file for another baseline grants nothing."""
        files = render(spec())
        approval = json.loads(files[f"{REQ_DIR}/approval.json"])
        approval["decision"]["baseline"] = "requirements-v5.0.0-draft.8"
        files[f"{REQ_DIR}/approval.json"] = json.dumps(approval, indent=2).encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "SIGNERS", "SIGNERS-ABSENT")

    # --- freeze direction and its gates --------------------------------------

    def test_a_held_freeze_direction_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["direction"].update(
            {"freeze_readiness": "HOLD"})), "DIRECTION", "DIRECTION-STANCE")

    def test_an_unconfirmed_direction_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["direction"].update(
            {"status": "PROPOSED"})), "DIRECTION", "DIRECTION-STATUS")

    def test_each_open_freeze_gate_is_named_with_its_id(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["direction"]["gates"][1].update(
            {"state": "PARTIAL"})), "GATES", "F12")

    def test_an_open_gate_reports_its_own_recorded_next_step(self):
        report = self.evaluate(lambda tree: tree["direction"]["gates"][0].update({"state": "OPEN"}))
        detail = self.fields(report)["GATES"]["open_items"][0]["detail"]
        self.assertIn("Individual semantic review", detail)
        self.assertIn("next step on record: none", detail)

    def test_an_unmapped_gate_vocabulary_token_does_not_close_a_gate(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["direction"]["gates"][0].update(
            {"state": "APPROVED"})), "GATES", "F01")

    def test_a_missing_gate_state_is_open(self):
        def mutate(tree):
            del tree["direction"]["gates"][0]["state"]
        self.assert_only_open(self.evaluate(mutate), "GATES", "F01")

    # --- change-request queue -------------------------------------------------

    def test_an_open_change_request_disposition_is_named_by_id(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["crs"]["CR-001"].update(
            {"disposition": "open"})), "CHANGE_REQUESTS", "CR-001")

    def test_a_direction_record_without_a_disposition_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["crs"]["CR-001"].update(
            {"disposition": None})), "CHANGE_REQUESTS", "CR-001")

    def test_publication_still_proposed_after_disposition_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["crs"]["CR-001"].update(
            {"published": "Proposed"})), "CHANGE_REQUESTS", "CR-001")

    def test_a_published_change_request_with_no_direction_record_is_open(self):
        files = render(spec())
        files[CHANGE_REQUEST_PATH] += (
            "| CR-002 | Omission | ZARC-VER-002 | detail | ARC-008 | impact | remedy | board "
            "| Proposed |\n").encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "CHANGE_REQUESTS",
                              "CHANGE-REQUESTS-UNTRACKED")

    # --- review queues --------------------------------------------------------

    def test_a_blanket_allocation_without_a_disposition_is_named(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["allocation"][0].update(
            {"Review_Disposition": "UNREVIEWED"})), "ALLOCATION_REVIEW", "ZARC-SAF-001")

    def test_a_disposition_that_names_no_reviewer_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["allocation"][0].update(
            {"Reviewer": ""})), "ALLOCATION_REVIEW", "ZARC-SAF-001")

    def test_a_disposition_without_a_date_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["allocation"][0].update(
            {"Review_Date": ""})), "ALLOCATION_REVIEW", "ZARC-SAF-001")

    def test_a_clause_awaiting_owner_disposition_is_named(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["clause_reviews"][0].update(
            {"Review_Status": "AI_ASSISTED_CANDIDATE_REVIEW; OWNER_DISPOSITION_PENDING"})),
            "CLAUSE_REVIEW", "ZARC-SAF-001.1")

    def test_a_requirement_with_no_semantic_review_record_is_named(self):
        self.assert_only_open(self.evaluate(lambda tree: tree.update(
            {"semantic_reviews": tree["semantic_reviews"][:1]})), "SEMANTIC_REVIEW", "ZARC-VER-002")

    def test_a_semantic_review_for_an_unknown_requirement_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["semantic_reviews"].append(
            {"Requirement_ID": "ZARC-GHOST-009", "Review_Status": "OWNER_DISPOSED",
             "Reviewed_Basis": "0" * 64})), "SEMANTIC_REVIEW", "ZARC-GHOST-009")

    def test_duplicate_semantic_review_records_are_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["semantic_reviews"].append(
            dict(tree["semantic_reviews"][0]))), "SEMANTIC_REVIEW", "ZARC-SAF-001")

    def test_a_semantic_review_awaiting_disposition_is_named(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["semantic_reviews"][0].update(
            {"Review_Status": "OWNER_DISPOSITION_PENDING"})), "SEMANTIC_REVIEW", "ZARC-SAF-001")

    def test_a_semantic_review_not_bound_to_the_current_text_is_stale(self):
        report = self.evaluate(lambda tree: tree["semantic_reviews"][0].update(
            {"Reviewed_Basis": "0" * 64}))
        self.assert_only_open(report, "SEMANTIC_REVIEW", "ZARC-SAF-001")
        self.assertEqual(self.fields(report)["SEMANTIC_REVIEW"]["metrics"]["unbound_ids"],
                         ["ZARC-SAF-001"])

    def test_edited_requirement_text_invalidates_the_review_bound_to_it(self):
        files = render(spec())
        files[f"{REQ_DIR}/requirements.csv"] = files[f"{REQ_DIR}/requirements.csv"].replace(
            b"refuse an uncertified profile", b"refuse an uncertified profile build")
        report = self.evaluate_from(files)
        self.assertIn(("SEMANTIC_REVIEW", "ZARC-SAF-001"), self.opened(report))

    def test_a_snapshot_that_says_the_review_is_not_complete_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["snapshot"].update(
            {"semantic_review": "NOT COMPLETED"})), "SEMANTIC_REVIEW", "SEMANTIC-REVIEW-RECORDED")

    # --- independent review ---------------------------------------------------

    def test_independent_review_not_recorded_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["owner"].update(
            {"independent_review": "NOT RECORDED"})), "INDEPENDENT_REVIEW",
            "INDEPENDENT-INDEPENDENT_REVIEW")

    def test_requirements_signature_not_recorded_is_open(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["owner"].update(
            {"formal_requirements_signature": "NOT RECORDED"})), "INDEPENDENT_REVIEW",
            "INDEPENDENT-FORMAL_REQUIREMENTS_SIGNATURE")

    def test_an_unresolved_architecture_review_finding_is_named(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["review_record"].__setitem__(
            1, "| RF-002 | S4 Safety | Blocker | Missing clause | ARC-012 | Open (CR) | Open |")),
            "INDEPENDENT_REVIEW", "RF-002")

    def test_a_freeze_already_recorded_is_reported_rather_than_re_verdicted(self):
        self.assert_only_open(self.evaluate(lambda tree: tree["owner"].update(
            {"formal_freeze": "requirements-v5.0.0"})), "INDEPENDENT_REVIEW",
            "FREEZE-ALREADY-RECORDED")

    # --- register status ------------------------------------------------------

    def test_a_draft_obligation_cannot_be_frozen(self):
        report = self.evaluate(lambda tree: tree["requirements"][1].update({"Status": "DRAFT"}))
        self.assert_only_open(report, "REGISTER", "ZARC-VER-002")
        self.assertEqual(self.fields(report)["REGISTER"]["metrics"]["draft_ids"], ["ZARC-VER-002"])

    def test_evidence_not_run_does_not_by_itself_block_a_freeze(self):
        report = self.evaluate(lambda tree: [row.update({"Evidence": "NOT RUN"})
                                             for row in tree["requirements"]])
        self.assertEqual(report["verdict"], "READY")
        self.assertIn("freeze preserves", self.fields(report)["REGISTER"]["metrics"]["note"])

    # --- the hand snapshot must not be trusted --------------------------------

    def test_a_snapshot_pin_that_no_longer_reproduces_is_open(self):
        files = render(spec())
        snapshot = json.loads(files[SNAPSHOT_PATH])
        drifted = snapshot["pins"][0]["path"]
        snapshot["pins"][0]["expected"] = "0" * 40
        files[SNAPSHOT_PATH] = json.dumps(snapshot, indent=2).encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "SNAPSHOT", f"SNAPSHOT-PIN-{drifted}")

    def test_a_snapshot_pin_whose_observed_value_is_self_inconsistent_is_open(self):
        files = render(spec())
        snapshot = json.loads(files[SNAPSHOT_PATH])
        drifted = snapshot["pins"][-1]["path"]
        snapshot["pins"][-1]["actual"] = "0" * 40
        files[SNAPSHOT_PATH] = json.dumps(snapshot, indent=2).encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "SNAPSHOT", f"SNAPSHOT-PIN-{drifted}")

    def test_a_pinned_file_that_is_absent_is_open(self):
        files = render(spec())
        snapshot = json.loads(files[SNAPSHOT_PATH])
        snapshot["pins"].append({"path": f"{REQ_DIR}/gone.csv", "expected": "0" * 40,
                                 "actual": "0" * 40})
        files[SNAPSHOT_PATH] = json.dumps(snapshot, indent=2).encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "SNAPSHOT",
                              f"SNAPSHOT-ABSENT-{REQ_DIR}/gone.csv")

    def test_snapshot_counts_that_disagree_with_the_register_are_open(self):
        files = render(spec())
        snapshot = json.loads(files[SNAPSHOT_PATH])
        snapshot["counts"]["requirements"] = 380
        files[SNAPSHOT_PATH] = json.dumps(snapshot, indent=2).encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "SNAPSHOT", "SNAPSHOT-COUNTS-requirements")

    def test_snapshot_status_counts_that_disagree_with_the_register_are_open(self):
        files = render(spec())
        snapshot = json.loads(files[SNAPSHOT_PATH])
        snapshot["status_counts"] = {"BASELINED": 380}
        files[SNAPSHOT_PATH] = json.dumps(snapshot, indent=2).encode("utf-8")
        self.assert_only_open(self.evaluate_from(files), "SNAPSHOT", "SNAPSHOT-STATUS-COUNTS")

    def test_a_snapshot_with_no_pins_at_all_is_open(self):
        files = render(spec())
        snapshot = json.loads(files[SNAPSHOT_PATH])
        snapshot["pins"] = []
        files[SNAPSHOT_PATH] = json.dumps(snapshot, indent=2).encode("utf-8")
        self.assertIn(("SNAPSHOT", "SNAPSHOT-NOPINS"), self.opened(self.evaluate_from(files)))

    def test_the_snapshot_is_not_credited_as_current_revision_without_history(self):
        report = gate.evaluate(materialize(render(spec())))
        metrics = self.fields(report)["SNAPSHOT"]["metrics"]
        self.assertNotEqual(metrics["snapshot_basis"], metrics["source_commit"])
        self.assertFalse(metrics["snapshot_is_current_revision"])
        self.assertEqual(report["verdict"], "READY")

    # --- refusal: nothing measured is not a verdict --------------------------

    def test_a_missing_controlled_input_is_refused_not_not_ready(self):
        for relative in (f"{REQ_DIR}/manifest.json", f"{REQ_DIR}/approval.json",
                         f"{REQ_DIR}/requirements.csv", f"{REQ_DIR}/clauses.csv",
                         f"{REQ_DIR}/trace.csv", DIRECTION_PATH, SNAPSHOT_PATH, BASELINE_PATH,
                         CHANGE_REQUEST_PATH, REVIEW_RECORD_PATH, f"{REVIEW_DIR}/clause-review.csv",
                         f"{REVIEW_DIR}/allocation-review.csv"):
            with self.subTest(missing=relative):
                root = self.build()
                (root / relative).unlink()
                with self.assertRaises(gate.Refused) as caught:
                    gate.evaluate(root)
                self.assertIn(relative, str(caught.exception))

    def test_a_malformed_controlled_input_is_refused(self):
        root = self.build()
        (root / f"{REQ_DIR}/manifest.json").write_text("{ not json", encoding="utf-8")
        with self.assertRaisesRegex(gate.Refused, "malformed JSON"):
            gate.evaluate(root)

    def test_an_unsupported_record_schema_is_refused(self):
        for relative in (DIRECTION_PATH, SNAPSHOT_PATH):
            with self.subTest(record=relative):
                root = self.build()
                path = root / relative
                document = json.loads(path.read_text(encoding="utf-8"))
                document["schema"] = str(document["schema"]) + "-2"
                path.write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaisesRegex(gate.Refused, "unsupported schema"):
                    gate.evaluate(root)

    def test_a_ragged_or_empty_csv_is_refused(self):
        root = self.build()
        (root / f"{REQ_DIR}/clauses.csv").write_bytes(b"Clause_ID,Parent_ID\nZARC-SAF-001.1\n")
        with self.assertRaisesRegex(gate.Refused, "ragged width"):
            gate.evaluate(root)
        root = self.build()
        (root / f"{REQ_DIR}/trace.csv").write_bytes(b"Requirement_ID,Verification_ID\n")
        with self.assertRaisesRegex(gate.Refused, "empty rows"):
            gate.evaluate(root)

    def test_no_semantic_review_records_at_all_is_refused(self):
        root = self.build()
        for path in (root / REVIEW_DIR).glob("requirements-*.csv"):
            path.unlink()
        with self.assertRaisesRegex(gate.Refused, "semantic review records"):
            gate.evaluate(root)

    def test_no_change_request_direction_documents_is_refused(self):
        root = self.build()
        (root / CR_DOC).unlink()
        with self.assertRaisesRegex(gate.Refused, "change-request directions"):
            gate.evaluate(root)

    def test_a_direction_record_with_no_gates_is_refused(self):
        with self.assertRaisesRegex(gate.Refused, "no readiness gates"):
            gate.evaluate(self.build(lambda tree: tree["direction"].update({"gates": []})))

    def test_a_refusal_is_not_reported_as_a_readiness_verdict(self):
        root = self.build()
        (root / f"{REQ_DIR}/approval.json").unlink()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(gate, "ROOT", root), redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(gate.main([]), 2)
        self.assertIn("REFUSED", err.getvalue())
        self.assertNotIn("NOT_READY", out.getvalue() + err.getvalue())
        self.assertNotIn("OPEN [", out.getvalue())

    # --- command surface -----------------------------------------------------

    def test_exit_zero_only_when_ready_and_one_when_it_is_not(self):
        with mock.patch.object(gate, "ROOT", self.build()), redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(["--quiet"]), 0)
        held = self.build(lambda tree: tree["direction"].update({"freeze_readiness": "HOLD"}))
        with mock.patch.object(gate, "ROOT", held), redirect_stdout(io.StringIO()), \
                redirect_stderr(io.StringIO()):
            self.assertEqual(gate.main(["--quiet"]), 1)

    def test_a_not_ready_verdict_is_printed_and_still_exits_one(self):
        held = self.build(lambda tree: tree["direction"].update({"freeze_readiness": "HOLD"}))
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(gate, "ROOT", held), redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(gate.main([]), 1)
        self.assertIn("OPEN [DIRECTION] DIRECTION-STANCE:", out.getvalue())
        self.assertIn("NOT_READY: requirements freeze readiness", err.getvalue())
        self.assertIn("Product acceptance: NOT RUN", err.getvalue())
        self.assertIn('"verdict": "NOT_READY"', out.getvalue())

    def test_json_report_is_written_only_under_build(self):
        root = self.build(lambda tree: tree["direction"].update({"freeze_readiness": "HOLD"}))
        with mock.patch.object(gate, "ROOT", root), redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(["--quiet", "--out", "build/gov/freeze.json"]), 1)
        report = json.loads((root / "build" / "gov" / "freeze.json").read_text(encoding="utf-8"))
        self.assertEqual(report["schema"], gate.REPORT_SCHEMA)
        self.assertEqual(report["verdict"], "NOT_READY")
        self.assertEqual(report["open_items"][0]["id"], "DIRECTION-STANCE")
        self.assertEqual(len(report["fields"]), len(FIELD_IDS))
        with mock.patch.object(gate, "ROOT", root), redirect_stderr(io.StringIO()):
            self.assertEqual(gate.main(["--quiet", "--out", "outside.json"]), 2)
            self.assertEqual(gate.main(["--quiet", "--out", "docs/outside.json"]), 2)
        self.assertFalse((root / "outside.json").exists())
        self.assertFalse((root / "docs" / "outside.json").exists())

    def test_summary_markdown_reports_the_verdict_and_the_open_fields(self):
        root = self.build(lambda tree: tree["crs"]["CR-001"].update({"disposition": "OPEN"}))
        summary = root / "step-summary.md"
        with mock.patch.object(gate, "ROOT", root), redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(["--quiet", "--summary", str(summary)]), 1)
        text = summary.read_text(encoding="utf-8")
        self.assertIn("## Requirements freeze readiness: NOT_READY", text)
        self.assertIn("- **CHANGE_REQUESTS**: Technical change-request dispositions are closed - "
                      "**OPEN** (1 item(s))", text)
        self.assertIn("- **APPROVAL**: Controlled requirements approval is signed - satisfied", text)
        self.assertIn("`CR-001`", text)
        self.assertIn("Product acceptance: NOT RUN", text)
        self.assertNotIn("|", text.splitlines()[0])

    def test_open_items_are_printed_with_ids_and_bounded_per_field(self):
        def mutate(tree):
            for row in tree["requirements"]:
                row["Status"] = "DRAFT"
            for index in range(3, 3 + 12):
                identifier = f"ZARC-SAF-{index:03d}"
                tree["requirements"].append({"ID": identifier, "Status": "DRAFT",
                                             "Evidence": "NOT RUN", "Scope": "H0",
                                             "Requirement": f"Obligation {index}.",
                                             "Acceptance": f"Observe {index}."})
                tree["semantic_reviews"].append({"Requirement_ID": identifier,
                                                 "Review_Status": "OWNER_DISPOSED"})

        root = self.build(mutate)
        out = io.StringIO()
        with mock.patch.object(gate, "ROOT", root), redirect_stdout(out), redirect_stderr(io.StringIO()):
            self.assertEqual(gate.main([]), 1)
        printed = out.getvalue()
        report = gate.evaluate(root)
        self.assertEqual(report["counts"]["open_items"], 14)
        named = [line.split("] ", 1)[1].split(":", 1)[0] for line in printed.splitlines()
                 if line.startswith("OPEN [REGISTER] ") and "more named" not in line]
        self.assertEqual(len(named), gate.MAX_ITEMS_PER_FIELD, printed)
        self.assertIn(f"OPEN [REGISTER] ... and {14 - gate.MAX_ITEMS_PER_FIELD} more named in the "
                      "JSON report", printed)
        self.assertNotIn("ZARC-SAF-014", named)
        self.assertEqual([line for line in printed.splitlines() if line.startswith("OPEN [")
                          and not line.startswith("OPEN [REGISTER]")], [])

    def test_output_survives_a_console_that_cannot_encode_the_prose(self):
        root = self.build(lambda tree: tree["direction"]["gates"][0].update(
            {"state": "OPEN", "next": "R\u00e9sumer l'\u00e9cart puis clore la revue."}))
        self.assertEqual(gate.evaluate(root)["verdict"], "NOT_READY")
        ascii_console = io.StringIO()
        gate.render(gate.evaluate(root), ascii_console)
        printed = ascii_console.getvalue()
        self.assertIn("OPEN [GATES] F01:", printed)
        self.assertIn("R\\xe9sumer", printed)  # escaped, not raised, on a console that cannot hold it
        self.assertNotIn("R\u00e9sumer", printed)
        utf8_console = type("Utf8Buffer", (io.StringIO,), {"encoding": "utf-8"})()
        gate.render(gate.evaluate(root), utf8_console)
        self.assertIn("R\u00e9sumer", utf8_console.getvalue())
        self.assertNotIn("\\xe9", utf8_console.getvalue())

    def test_console_output_never_raises_for_unencodable_prose(self):
        root = self.build(lambda tree: tree["review_record"].__setitem__(
            0, "| RF-001 | S\u00e9curit\u00e9 | Major | \u2014 | ARC-008 | \u2014 | Open |"))
        with mock.patch.object(gate, "ROOT", root), redirect_stdout(io.StringIO()) as out, \
                redirect_stderr(io.StringIO()):
            self.assertEqual(gate.main([]), 1)
        self.assertIn("OPEN [INDEPENDENT_REVIEW] RF-001:", out.getvalue())

    def test_absent_git_history_is_reported_and_not_assumed(self):
        report = gate.evaluate(self.build())
        self.assertRegex(report["source_commit"], r"^([0-9a-f]{40}|UNAVAILABLE)$")
        self.assertEqual(report["verdict"], "READY")


class FreezeReadinessLiveTreeTests(unittest.TestCase):
    """The gate must run against the real tree it was written for, not only fixtures."""

    @classmethod
    def setUpClass(cls):
        cls.report = gate.evaluate(gate.ROOT)

    def test_the_repository_tree_produces_a_verdict_without_error(self):
        self.assertIn(self.report["verdict"], {"READY", "NOT_READY"})
        self.assertGreaterEqual(self.report["counts"]["fields"], len(FIELD_IDS))

    def test_the_repository_field_ids_match_the_synthetic_contract(self):
        self.assertEqual([entry["id"] for entry in self.report["fields"]], list(FIELD_IDS))

    def test_no_open_item_is_empty_or_unattributable(self):
        for row in self.report["open_items"]:
            self.assertIn(row["field"], FIELD_IDS)
            self.assertTrue(row["id"], row)
            self.assertTrue(len(row["detail"]) > 20, row)
            self.assertLessEqual(len(row["detail"]), gate.MAX_DETAIL, row["id"])
        for entry in self.report["fields"]:
            self.assertEqual(entry["satisfied"], not entry["open_items"], entry["id"])

    def test_a_hand_record_admitting_no_evidence_is_never_inherited_as_evidence(self):
        """If the snapshot still says NOT COMPLETED / NOT RECOMPUTED, its field stays open."""
        snapshot = json.loads((gate.ROOT / gate.SNAPSHOT).read_text(encoding="utf-8"))
        fields = {entry["id"]: entry for entry in self.report["fields"]}
        if gate.PLACEHOLDER.search(str(snapshot.get("semantic_review", ""))):
            self.assertIn("SEMANTIC-REVIEW-RECORDED",
                          [row["id"] for row in fields["SEMANTIC_REVIEW"]["open_items"]])
        if gate.PLACEHOLDER.search(str(snapshot.get("publication_sha256", ""))):
            self.assertIn("PUBLICATION-RECORDED",
                          [row["id"] for row in fields["PUBLICATION"]["open_items"]])
        self.assertFalse(fields["SEMANTIC_REVIEW"]["satisfied"] and
                         gate.PLACEHOLDER.search(str(snapshot.get("semantic_review", ""))))

    def test_the_report_never_leaks_a_host_path_or_absolute_destination(self):
        text = json.dumps(self.report)
        for fragment in (str(gate.ROOT), "C:\\", "/home/", "/Users/"):
            self.assertNotIn(fragment, text)


if __name__ == "__main__":
    unittest.main()
