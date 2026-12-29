"""The baseline approval anchor must be able to admit, reject and refuse.

B-02: `docs/verify_requirements.py` resolves the trust anchor for the active
revision, but no in-repo anchor existed, so `ssh-keygen -Y verify` had no trust
root and an APPROVED record could not be established or refuted. These tests use a
throwaway key pair generated under `build/` — never a human private key, never a
committed key — and prove the four properties the anchor mechanism must have:

  a. a signature by an admitted key passes;
  b. a signature by an unadmitted key fails;
  c. a tampered payload fails;
  d. a missing anchor is reported as NOT RUN instead of being skipped.
"""
# SPDX-License-Identifier: Apache-2.0
import base64
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "test-requirements-anchor"
SIGNERS_DIR = ROOT / ".github" / "allowed-signers"

spec = importlib.util.spec_from_file_location(
    "verify_requirements", ROOT / "docs/verify_requirements.py")
check = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = check
spec.loader.exec_module(check)


def ssh_keygen_executable():
    """The ssh-keygen this suite may drive, or a skip that names the probe.

    Absent tool -> a legitimate skip that states what was searched for. Present tool
    -> the caller owns whatever it returns, and a non-zero exit from it is a failure.
    That split is the whole point: a bare skip on a return code cannot tell "no
    ssh-keygen installed" apart from "ssh-keygen installed and refusing to work", and
    the second one is a defect in the mechanism this file exists to prove.
    """
    executable = shutil.which("ssh-keygen")
    if executable is None:
        raise unittest.SkipTest("probed shutil.which('ssh-keygen') on PATH: absent")
    return executable


def ssh_keygen(*arguments, **kwargs):
    return subprocess.run([ssh_keygen_executable(), *arguments], capture_output=True,
                          text=True, **kwargs)


def signing_key(name):
    """A fresh throwaway key under build/, not tracked and not a human's."""
    BUILD.mkdir(parents=True, exist_ok=True)
    path = BUILD / name
    if path.exists():
        path.unlink()
    for suffix in ("", ".pub"):
        candidate = Path(str(path) + suffix)
        if candidate.exists():
            candidate.unlink()
    made = ssh_keygen("-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(path))
    if made.returncode != 0:
        raise AssertionError(
            "ssh-keygen is installed and still could not create a throwaway test key "
            "(exit %s): %s" % (made.returncode, made.stderr.strip()[:300]))
    key_type, material, _comment = (BUILD / f"{name}.pub").read_text(encoding="utf-8").split()
    return str(path), key_type, material


def anchor_file(directory, entries):
    path = Path(directory) / "allowed_signers"
    path.write_text("".join(f"{line}\n" for line in entries), encoding="utf-8")
    return path


def sign(decision, key_path):
    """Sign the canonical decision bytes in the approval namespace, as a signer would."""
    with tempfile.TemporaryDirectory() as temp:
        payload = Path(temp) / "decision.json"
        payload.write_bytes(check.canonical_decision(decision))
        made = ssh_keygen("-Y", "sign", "-n", check.APPROVAL_NAMESPACE, "-f", key_path, str(payload))
        if made.returncode != 0:
            raise AssertionError(
                "ssh-keygen is installed and still could not sign the test payload "
                "(exit %s): %s" % (made.returncode, made.stderr.strip()[:300]))
        return (Path(temp) / "decision.json.sig").read_text(encoding="utf-8")


def decision(signer="delegate", approved_at="2026-12-18T00:00:00Z", scope="the recorded terminology revision",
             status="APPROVED"):
    return {"acceptance_evidence": "NOT RUN", "approval_scope": check.SCOPE,
            "approved_at": approved_at, "artifact_sha256": {"software-requirements.docx": "d" * 64},
            "baseline": check.BASELINE, "change_request": "NONE",
            "manifest_sha256": "7" * 64, "selected_scope": scope, "signer": signer,
            "status": status}


class AnchorFormatTests(unittest.TestCase):
    """The anchor's file format and location are part of the mechanism."""

    def test_anchor_is_named_for_the_active_revision(self):
        self.assertEqual(check.default_signers_path().name, check.BASELINE)
        self.assertEqual(check.default_signers_path().parent.name, "allowed-signers")

    def test_active_revision_anchor_file_exists_and_parses(self):
        state = check.anchor_state(check.default_signers_path())
        self.assertNotEqual(state["state"], "NOT RUN", state["reason"])
        self.assertFalse(state["problems"], state["problems"])

    def test_comments_admit_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            path = anchor_file(temp, ["# a reviewer's note, not a key", ""])
            self.assertEqual(check.anchor_state(path)["state"], "EMPTY")

    def test_entry_must_bind_the_approval_namespace(self):
        with tempfile.TemporaryDirectory() as temp:
            material = base64.b64encode(b"x" * 48).decode()
            state = check.anchor_state(anchor_file(
                temp, [f"delegate namespaces=\"other-purpose\" ssh-ed25519 {material}"]))
            self.assertEqual(state["state"], "EMPTY")
            self.assertIn("namespaces", state["problems"][0])

    def test_key_material_must_be_decodable_and_principal_wellformed(self):
        with tempfile.TemporaryDirectory() as temp:
            state = check.anchor_state(anchor_file(
                temp, ["delegate namespaces=\"zarc-requirements-approval\" ssh-ed25519 not base64!!",
                       "bad principal! namespaces=\"zarc-requirements-approval\" ssh-ed25519 "
                       + base64.b64encode(b"y" * 48).decode()]))
            self.assertEqual(state["state"], "EMPTY")
            self.assertEqual(len(state["problems"]), 2)


ANCHOR_PATH_MARKER = re.compile(r"^<!-- anchor-path: (\S+) -->$", re.M)

class AnchorDocumentationTests(unittest.TestCase):
    """The written procedure must name the path the resolver actually reads.

    PRD-175: after the version-identity unification `BASELINE` is the unversioned
    snapshot name, so `default_signers_path()` is `.github/allowed-signers/
    requirements`. The README and the anchor header previously described the
    revision string `requirements-v3.0.0-terminology-draft.1` as the filename, and
    a reviewer following them would create an anchor the verifier never consults
    while believing a trust root exists.
    """

    def documented_path(self):
        """The single path the README declares, or a test failure."""
        found = ANCHOR_PATH_MARKER.findall((SIGNERS_DIR / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(len(found), 1, f"README must declare exactly one anchor path, found {found}")
        return found[0]

    def test_readme_declares_the_derived_anchor_path(self):
        self.assertEqual(self.documented_path(), check.display(check.default_signers_path()))
        self.assertEqual(self.documented_path(), ".github/allowed-signers/requirements")

    def test_documented_anchor_path_exists_in_the_repository(self):
        """A procedure that points at an absent file cannot be followed safely."""
        self.assertTrue((ROOT / self.documented_path()).is_file(),
                        f"README names {self.documented_path()}, which does not exist")

    def test_anchor_header_names_the_same_path(self):
        header = (ROOT / self.documented_path()).read_text(encoding="utf-8")
        self.assertIn(self.documented_path(), header)
        self.assertIn(check.BASELINE, header)

    def test_revision_string_is_never_documented_as_an_anchor_path(self):
        forbidden = "allowed-signers/requirements-v3.0.0-terminology-draft"
        offenders = [path.name for path in sorted(SIGNERS_DIR.iterdir())
                     if path.is_file() and forbidden in path.read_text(encoding="utf-8")]
        self.assertEqual([], offenders)
        self.assertFalse((SIGNERS_DIR / "requirements-v3.0.0-terminology-draft.1").exists())

    def test_readme_reports_the_measured_anchor_state_of_every_anchor(self):
        """Each anchor file present here is listed with the state the verifier sees."""
        readme = (SIGNERS_DIR / "README.md").read_text(encoding="utf-8")
        rows = {line.split("|")[1].strip().strip("`"): line
                for line in readme.splitlines() if line.startswith("| `")}
        anchors = sorted(p.name for p in SIGNERS_DIR.iterdir()
                         if p.is_file() and p.name != "README.md")
        self.assertTrue(anchors)
        for name in anchors:
            self.assertIn(name, rows, f"README table has no row for {name}")
            state = check.anchor_state(SIGNERS_DIR / name)["state"]
            self.assertIn(f"`{state}`", rows[name],
                          f"README row for {name} does not state anchor state {state}")
            consulted = name == check.BASELINE
            self.assertEqual(consulted, "| yes" in rows[name],
                             f"README disagrees with the resolver on whether {name} is consulted")


class AnchorVerificationTests(unittest.TestCase):
    """A signature is decided by the anchor, never assumed."""

    @classmethod
    def setUpClass(cls):
        ssh_keygen_executable()
        cls.admitted = signing_key("admitted")
        cls.other = signing_key("unadmitted")

    def anchor_with(self, directory, key, principal="delegate"):
        key_type, material = key[1], key[2]
        return anchor_file(directory, [f'{principal} namespaces="{check.APPROVAL_NAMESPACE}" '
                                       f"{key_type} {material}"])

    def test_admitted_key_signature_passes(self):
        record = decision()
        signature = sign(record, self.admitted[0])
        with tempfile.TemporaryDirectory() as temp:
            anchor = check.anchor_state(self.anchor_with(temp, self.admitted))
            self.assertEqual(anchor["state"], "PRESENT")
            self.assertEqual(check.verify_approval_signature(record, signature, anchor)[0], "PASS")

    def test_unadmitted_key_signature_fails(self):
        record = decision()
        signature = sign(record, self.other[0])
        with tempfile.TemporaryDirectory() as temp:
            anchor = check.anchor_state(self.anchor_with(temp, self.admitted))
            verdict, detail = check.verify_approval_signature(record, signature, anchor)
            self.assertEqual(verdict, "FAIL", detail)

    def test_admitted_principal_signed_by_a_different_key_fails(self):
        """The anchor names the key, so a new key under the same principal is refused."""
        record = decision()
        signature = sign(record, self.other[0])
        with tempfile.TemporaryDirectory() as temp:
            path = self.anchor_with(temp, self.admitted)
            anchor = check.anchor_state(path)
            verdict, detail = check.verify_approval_signature(record, signature, anchor)
            self.assertEqual(verdict, "FAIL", detail)
            # ... and ssh-keygen reaches the same conclusion on its own.
            check2 = subprocess.run(
                ["ssh-keygen", "-Y", "verify", "-f", str(path), "-I", "delegate",
                 "-n", check.APPROVAL_NAMESPACE, "-s", "-"],
                input=check.canonical_decision(record), capture_output=True)
            self.assertNotEqual(check2.returncode, 0)

    def test_tampered_payload_fails(self):
        record = decision()
        signature = sign(record, self.admitted[0])
        for field, value in (("approved_at", "2027-01-01T00:00:00Z"),
                             ("selected_scope", "a wider scope than approved"),
                             ("acceptance_evidence", "COMPLETE"),
                             ("signer", "another-principal")):
            with self.subTest(field=field):
                forged = dict(record, **{field: value})
                with tempfile.TemporaryDirectory() as temp:
                    anchor = check.anchor_state(self.anchor_with(temp, self.admitted))
                    verdict, detail = check.verify_approval_signature(forged, signature, anchor)
                    self.assertEqual(verdict, "FAIL", detail)

    def test_missing_anchor_is_not_run(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "no-such-anchor"
            anchor = check.anchor_state(path)
            self.assertEqual(anchor["state"], "NOT RUN")
            self.assertIn("has not admitted a signing key", anchor["reason"])
            self.assertEqual(check.verify_approval_signature(decision(), "x", anchor)[0], "NOT RUN")
            self.assertEqual(check.anchor_state(None)["state"], "NOT RUN")


class ApprovalStateTests(unittest.TestCase):
    """The verifier reports the anchor rather than skipping the check."""

    def payload(self, directory, record, signers, require_approved=True):
        payload = b'{"schema": 2}\n'
        manifest = {"change_request": record["change_request"],
                    "artifact_sha256": record["artifact_sha256"]}
        record = dict(record, manifest_sha256=hashlib.sha256(payload).hexdigest())
        (directory / "approval.json").write_text(
            json.dumps({"decision": record, "signature": record.pop("signature", None)}),
            encoding="utf-8")
        return payload, manifest, signers, require_approved

    def anchor_with(self, directory, key):
        return anchor_file(directory, [f'delegate namespaces="{check.APPROVAL_NAMESPACE}" '
                                       f"{key[1]} {key[2]}"])

    def test_approved_without_any_anchor_is_reported_not_run(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "snapshot"
            directory.mkdir()
            record = decision()
            signature = sign(record, signing_key("reported")[0])
            payload, manifest, signers, required = self.payload(
                directory, dict(record, signature=signature), Path(temp) / "absent-anchor", True)
            with self.assertRaisesRegex(ValueError, "NOT RUN"):
                check.validate_approval(payload, manifest, directory, signers, required, signers)

    def test_approved_with_an_empty_anchor_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "snapshot"
            directory.mkdir()
            record = decision()
            signature = sign(record, signing_key("empty-anchor")[0])
            anchor = anchor_file(directory, ["# admitted keys go below this line"])
            payload, manifest, _, required = self.payload(
                directory, dict(record, signature=signature), anchor, True)
            with self.assertRaisesRegex(ValueError, "admits no key"):
                check.validate_approval(payload, manifest, directory, anchor, required, anchor)

    def test_recorded_approval_still_binds_the_live_digests(self):
        """A signature does not substitute for the digest bindings."""
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / "snapshot"
            directory.mkdir()
            key = signing_key("bindings")
            record = decision()
            signature = sign(record, key[0])
            anchor = self.anchor_with(directory, key)
            payload = b'{"schema": 2}\n'
            manifest = {"change_request": record["change_request"],
                        "artifact_sha256": record["artifact_sha256"]}
            stale = dict(record, manifest_sha256="0" * 64, signature=signature)
            (directory / "approval.json").write_text(json.dumps(
                {"decision": stale, "signature": signature}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "approval/hash binding"):
                check.validate_approval(payload, manifest, directory, anchor, True, anchor)


class ApprovalStateMachineTests(unittest.TestCase):
    """B-01: both states are verifiable, each against its own evidence demand."""

    def setUp(self):
        ssh_keygen_executable()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "snapshot"
        self.directory.mkdir()
        self.payload = b'{"schema": 2}\n'

    def write(self, record, signature):
        record = dict(record, manifest_sha256=check.sha256(self.payload))
        manifest = {"change_request": record["change_request"],
                    "artifact_sha256": record["artifact_sha256"]}
        (self.directory / "approval.json").write_text(
            json.dumps({"decision": record, "signature": signature}), encoding="utf-8")
        return manifest, record

    def pending(self, **overrides):
        return dict(decision(status="PENDING", approved_at=None, scope=None,
                             signer=None), **overrides)

    def test_pending_is_a_valid_state_and_reports_the_anchor(self):
        manifest, record = self.write(self.pending(), None)
        result = check.validate_approval(self.payload, manifest, self.directory, None, False,
                                        check.default_signers_path())
        self.assertEqual(result["status"], "PENDING")
        # A missing anchor is reported on the pending path, never silently skipped.
        self.assertEqual(result["anchor"]["state"], "NOT RUN")
        self.assertEqual(result["signature"], "NOT RUN")

    def test_pending_that_claims_assent_is_rejected(self):
        for field, value in (("signer", "delegate"), ("approved_at", "2026-12-18T00:00:00Z"),
                             ("selected_scope", "everything")):
            with self.subTest(field=field):
                manifest, _ = self.write(self.pending(**{field: value}), None)
                with self.assertRaisesRegex(ValueError, "claims assent"):
                    check.validate_approval(self.payload, manifest, self.directory, None, False)

    def test_a_gate_that_demands_approval_refuses_a_pending_record(self):
        manifest, _ = self.write(self.pending(), None)
        with self.assertRaisesRegex(ValueError, "pending"):
            check.validate_approval(self.payload, manifest, self.directory, None, True)

    def test_any_other_state_is_rejected(self):
        for status in ("APPROVING", "BASELINED", "", None):
            with self.subTest(status=status):
                manifest, _ = self.write(self.pending(status=status), None)
                with self.assertRaisesRegex(ValueError, "outside the controlled states"):
                    check.validate_approval(self.payload, manifest, self.directory, None, False)

    def test_an_approved_record_with_an_admitted_key_verifies(self):
        """The APPROVED branch is reachable: the gate is not a tautology."""
        key = signing_key("state-machine")
        record = dict(decision(), manifest_sha256=check.sha256(self.payload))
        anchor = anchor_file(self.directory, [f'delegate namespaces="{check.APPROVAL_NAMESPACE}" '
                                              f"{key[1]} {key[2]}"])
        manifest, record = self.write(record, sign(record, key[0]))
        result = check.validate_approval(self.payload, manifest, self.directory, anchor, True, anchor)
        self.assertEqual(result["status"], "APPROVED")
        self.assertEqual((result["anchor"]["state"], result["signature"]), ("PRESENT", "PASS"))

    def test_approved_without_the_anchor_fails_and_is_not_reported_as_pending(self):
        key = signing_key("no-anchor-approved")
        record = dict(decision(), manifest_sha256=check.sha256(self.payload))
        manifest, record = self.write(record, sign(record, key[0]))
        with self.assertRaisesRegex(ValueError, "NOT RUN"):
            check.validate_approval(self.payload, manifest, self.directory,
                                   self.directory / "absent-anchor", True)


if __name__ == "__main__":
    unittest.main()
