# SPDX-License-Identifier: Apache-2.0
"""Negative-case regressions for the assessment evidence-pin gate.

Every test breaks exactly one honesty property and requires the gate to refuse it.
A gate whose tampered case passes is not a gate.
"""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from engineering.tooling.pipeline import verify_assessment_pins as gate


def git(root, *args):
    return subprocess.run(["git", *args], cwd=str(root), check=True, capture_output=True)


def head(root):
    return git(root, "rev-parse", "HEAD").stdout.decode().strip()


def tree(root, revision):
    return gate.tree_at(root, revision)


def content_digest(root, revision, path):
    """SHA-256 of the bytes committed at a revision, the declared content identity."""
    return sha256(git(root, "show", f"{revision}:{path}").stdout).hexdigest()


def pin(root, revision, path, algorithm):
    tree_map = tree(root, revision)
    return tree_map[path] if algorithm == "git-blob-sha1" else content_digest(root, revision, path)


def write_records(root, records):
    (root / gate.ASSESSMENT_PATH).write_bytes(
        (json.dumps({"schema": gate.ASSESSMENT_SCHEMA, "records": records},
                    indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


class AssessmentPinGateTests(unittest.TestCase):
    """A two-commit fixture: a reviewed base, then a main line that moved away from it."""

    def fixture(self, folder):
        root = Path(folder).resolve()
        git(root, "init", "-q")
        git(root, "config", "user.email", "pin-gate@example.invalid")
        git(root, "config", "user.name", "Pin Gate Fixture")
        (root / "src").mkdir()
        (root / "src/observed.py").write_bytes(b"value = 1\n")
        (root / "src/retired.py").write_bytes(b"gone = True\n")
        (root / "LICENSE").write_bytes(b"MIT text\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "reviewed base")
        base = head(root)
        (root / "src/observed.py").write_bytes(b"value = 2\n")
        git(root, "rm", "-q", "src/retired.py")
        git(root, "commit", "-qm", "main moved on")
        records = [
            {"requirement_id": "REQ-A", "reviewed_base": base, "allocation_review_base": base,
             "pin_algorithm": "sha256-blob-bytes",
             "reviewed_files": {path: pin(root, base, path, "sha256-blob-bytes")
                                for path in ("src/observed.py", "src/retired.py", "LICENSE")}},
            {"requirement_id": "REQ-B", "reviewed_base": base, "allocation_review_base": base,
             "pin_algorithm": "git-blob-sha1",
             "reviewed_files": {"src/observed.py": pin(root, base, "src/observed.py", "git-blob-sha1")}},
        ]
        (root / gate.ASSESSMENT_PATH.parent).mkdir(parents=True, exist_ok=True)
        write_records(root, records)
        git(root, "add", "-A")
        git(root, "commit", "-qm", "register")
        ledger, _changed = gate.write_ledger(root)
        self.assertEqual(ledger["drifted_pins"], 3)
        return root, base, records

    def records_of(self, root):
        return json.loads((root / gate.ASSESSMENT_PATH).read_bytes().decode("utf-8"))["records"]

    def store(self, root, records, message="register changed"):
        write_records(root, records)
        git(root, "add", "-A")
        git(root, "commit", "-qm", message)

    def test_honest_register_passes_and_accounts_drift(self):
        with tempfile.TemporaryDirectory() as folder:
            root, base, _records = self.fixture(folder)
            result = gate.verify(root)
            self.assertEqual(result["findings"], [], result["findings"])
            self.assertEqual(result["records"], 2)
            self.assertEqual(result["identity_failures"], 0)
            self.assertEqual(result["pin_algorithm_counts"], {"sha256-blob-bytes": 1, "git-blob-sha1": 1})
            # The drifted pins stay pinned to their base; the ledger only counts them.
            self.assertEqual(result["drift_states"],
                             {"CONTENT_CHANGED_AT_HEAD": 2, "PATH_ABSENT_AT_HEAD": 1})
            self.assertEqual(result["acceptance"], "NOT RUN")
            self.assertEqual(git(root, "show", f"{base}:src/retired.py").stdout, b"gone = True\n")
            ledger = json.loads((root / gate.LEDGER_PATH).read_bytes().decode("utf-8"))
            self.assertEqual(ledger["not_evidence_of"],
                             ["re-test", "re-qualification", "re-verification", "acceptance", "certification"])
            with patch.object(gate, "ROOT", root):
                self.assertEqual(gate.main([]), 0)

    def test_tampered_content_digest_is_refused(self):
        for algorithm, rid, forged in (("sha256-blob-bytes", "REQ-A", "0" * 64),
                                       ("git-blob-sha1", "REQ-B", "9" * 40)):
            with self.subTest(algorithm=algorithm), tempfile.TemporaryDirectory() as folder:
                root, _base, records = self.fixture(folder)
                records[0 if rid == "REQ-A" else 1]["reviewed_files"]["src/observed.py"] = forged
                self.store(root, records, "forged pin")
                result = gate.verify(root)
                self.assertEqual([row["state"] for row in result["failures"]], ["PIN_NOT_AT_REVIEWED_BASE"])
                self.assertTrue(any("is not declared" in message for message in result["findings"]),
                                result["findings"])
                with patch.object(gate, "ROOT", root):
                    self.assertEqual(gate.main([]), 1)

    def test_pin_for_path_absent_at_declared_base_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root, base, records = self.fixture(folder)
            self.assertNotIn("docs/late-only.md", tree(root, base))
            records[1]["reviewed_files"]["docs/late-only.md"] = "a" * 40
            self.store(root, records, "pin absent at the declared base")
            result = gate.verify(root)
            self.assertEqual([row["state"] for row in result["failures"]], ["ABSENT_AT_REVIEWED_BASE"])
            self.assertTrue(any("is not declared" in message for message in result["findings"]),
                            result["findings"])

    def test_record_base_outside_the_repository_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root, _base, records = self.fixture(folder)
            records[1]["reviewed_base"] = "f" * 40
            self.store(root, records, "base outside the repository")
            with self.assertRaisesRegex(ValueError, "does not name an exact commit"):
                gate.verify(root)

    def test_missing_or_unknown_algorithm_is_refused(self):
        for label, mutate in (
                ("undeclared", lambda row: row.pop("pin_algorithm")),
                ("unknown", lambda row: row.update(pin_algorithm="sha512-blob-bytes"))):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as folder:
                root, _base, records = self.fixture(folder)
                mutate(records[0])
                with self.assertRaisesRegex(ValueError, "pin algorithm" if label == "unknown"
                                            else "omits pin_algorithm"):
                    gate.check_records(records)

    def test_pin_length_contradicting_the_algorithm_is_refused(self):
        for label, mutate in (
                ("wrong length", lambda root, base, row: row["reviewed_files"].update(
                    LICENSE="a" * 40)),
                ("mixed field", lambda root, base, row: row["reviewed_files"].update(
                    LICENSE=tree(root, base)["LICENSE"]))):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as folder:
                root, base, records = self.fixture(folder)
                mutate(root, base, records[0])
                with self.assertRaisesRegex(ValueError, "contradict declared algorithm"):
                    gate.check_records(records)

    def test_undeclared_mismatch_cannot_be_cleared_by_a_vague_declaration(self):
        with tempfile.TemporaryDirectory() as folder:
            root, base, records = self.fixture(folder)
            records[0]["reviewed_files"]["LICENSE"] = sha256(b"MIT text\r\n").hexdigest()
            for declaration in (
                    {"status": "PASS", "reported_at": "2026-12-13",
                     "reason": "PIN_DIGEST_HASHED_CRLF_WORKING_COPY_BYTES",
                     "non_validating_pins": {"LICENSE": {}}},
                    {"status": "NOT_VALIDATING", "reported_at": "2026-12-13",
                     "reason": "PIN_REVIEWED_LONG_AGO",
                     "non_validating_pins": {"LICENSE": {
                         "recorded_identity": records[0]["reviewed_files"]["LICENSE"],
                         "identity_at_reviewed_base": "b" * 64,
                         "explanation": "The reason is not one of the recorded formats."}}},
                    {"status": "NOT_VALIDATING", "reported_at": "2026-12-13",
                     "reason": "PIN_DIGEST_HASHED_CRLF_WORKING_COPY_BYTES",
                     "non_validating_pins": {"LICENSE": {
                         "recorded_identity": records[0]["reviewed_files"]["LICENSE"],
                         "identity_at_reviewed_base": content_digest(root, base, "LICENSE"),
                         "explanation": "too short"}}}):
                with self.subTest(declaration=declaration["reason"]):
                    records[0]["pin_validation"] = declaration
                    with self.assertRaises(ValueError):
                        gate.check_records(records)

    def test_mismatch_requires_an_accurate_honest_declaration(self):
        with tempfile.TemporaryDirectory() as folder:
            root, base, records = self.fixture(folder)
            forged = sha256(b"MIT text\r\n").hexdigest()
            records[0]["reviewed_files"]["LICENSE"] = forged
            self.store(root, records, "working-copy hashed pin")
            self.assertTrue(any("is not declared" in message for message in gate.verify(root)["findings"]))
            # Declaring the failure honestly clears the finding without minting a fresh
            # pin: the recorded value is kept and the record states it does not reproduce.
            records = self.records_of(root)
            records[0]["pin_validation"] = {
                "status": "NOT_VALIDATING", "reported_at": "2026-12-13",
                "reason": "PIN_DIGEST_HASHED_CRLF_WORKING_COPY_BYTES",
                "non_validating_pins": {"LICENSE": {
                    "recorded_identity": forged,
                    "identity_at_reviewed_base": content_digest(root, base, "LICENSE"),
                    "explanation": "The recorded identity hashes CRLF working-copy bytes, not the "
                                   "committed blob at the declared base; nothing was re-tested."}}}
            self.store(root, records, "declared non-validating pin")
            self.assertEqual(gate.verify(root)["findings"], [])
            self.assertEqual(gate.verify(root)["declared_non_validating_pins"], 1)
            self.assertEqual(gate.load_records(root / gate.ASSESSMENT_PATH)[0]["reviewed_files"]["LICENSE"],
                             forged)

    def test_declaration_covering_a_valid_pin_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root, base, records = self.fixture(folder)
            records[0]["pin_validation"] = {
                "status": "NOT_VALIDATING", "reported_at": "2026-12-13",
                "reason": "PIN_DIGEST_HASHED_CRLF_WORKING_COPY_BYTES",
                "non_validating_pins": {"LICENSE": {
                    "recorded_identity": records[0]["reviewed_files"]["LICENSE"],
                    "identity_at_reviewed_base": content_digest(root, base, "LICENSE"),
                    "explanation": "This pin does reproduce, so the declaration is false."}}}
            self.store(root, records, "false declaration")
            self.assertTrue(any("reproduces at its declared base" in message
                                for message in gate.verify(root)["findings"]))

    def test_ledger_does_not_silently_absorb_movement(self):
        for label, mutate in (
                ("new pin", lambda root, base, records: records[1]["reviewed_files"].update(
                    **{"LICENSE": tree(root, head(root))["LICENSE"]})),
                ("restored path", lambda root, base, records: (
                    (root / "src/retired.py").write_bytes(b"gone = True\n"),
                    records[0]["reviewed_files"].__setitem__(
                        "src/retired.py", content_digest(root, base, "src/retired.py"))))):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as folder:
                root, base, records = self.fixture(folder)
                mutate(root, base, records)
                self.store(root, records, "unaccounted movement")
                findings = gate.verify(root)["findings"]
                self.assertTrue(findings, "the drift ledger must be recomputed, not trusted")

    def test_written_bytes_never_carry_crlf(self):
        with tempfile.TemporaryDirectory() as folder:
            root, _base, _records = self.fixture(folder)
            for relative in (gate.ASSESSMENT_PATH, gate.LEDGER_PATH):
                self.assertNotIn(b"\r\n", (root / relative).read_bytes(), relative)
            self.assertEqual(gate.verify(root)["findings"], [])

    def test_bulk_refresh_to_head_would_not_make_the_gate_green(self):
        with tempfile.TemporaryDirectory() as folder:
            root, base, records = self.fixture(folder)
            current = tree(root, head(root))
            # The tempting "make it pass" edit: re-point every pin and base at HEAD.
            for row in records:
                row["reviewed_base"] = head(root)
                row["allocation_review_base"] = head(root)
                row["reviewed_files"] = {
                    path: (current[path] if row["pin_algorithm"] == "git-blob-sha1"
                           else content_digest(root, head(root), path))
                    for path in row["reviewed_files"] if path in current}
            self.store(root, records, "bulk pin refresh")
            findings = gate.verify(root)["findings"]
            self.assertTrue(any("drift ledger" in message for message in findings), findings)

    def test_ledger_refresh_requires_a_clean_checkout_and_never_rewrites_the_register(self):
        """The workflow refreshes the ledger on a dirty tree, so the refusal is load-bearing.

        A ledger regenerated from uncommitted bytes would report drift that no revision
        contains, which is the same class of false evidence as a refreshed pin. The register
        itself is reviewer-owned and must survive a refresh untouched.
        """
        with tempfile.TemporaryDirectory() as folder:
            root, _base, _records = self.fixture(folder)
            register = (root / gate.ASSESSMENT_PATH).read_bytes()
            (root / "src/observed.py").write_bytes(b"value = 3 without a reviewer record\n")
            with self.assertRaises(ValueError) as caught:
                gate.write_ledger(root)
            self.assertIn("clean tracked checkout", str(caught.exception))
            self.assertEqual((root / "src/observed.py").read_bytes(),
                             b"value = 3 without a reviewer record\n",
                             "a refused refresh must not repair the tree it rejected")
            git(root, "restore", "--", "src/observed.py")
            _ledger, changed = gate.write_ledger(root)
            self.assertFalse(changed, "a refresh over unchanged committed bytes writes nothing new")
            self.assertEqual((root / gate.ASSESSMENT_PATH).read_bytes(), register,
                             "the gate never rewrites the controlled assessment register")


if __name__ == "__main__":
    unittest.main()
