"""A baseline approval route must refuse what it cannot verify."""
# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engineering.tooling.governance.baseline_approval import (
    APPROVAL,
    BASELINE_RECORD,
    MANIFEST,
    SIGNERS,
    canonical,
    freeze,
    git,
    main,
    sign,
    status,
    verify_signature,
)

BASELINE = "requirements-v3.0.0-terminology-draft.1"
SIGNER = "test-delegate"
MANIFEST_BYTES = b'{"baseline": "requirements-v3.0.0-terminology-draft.1"}\n'


def decision():
    digest = hashlib.sha256(MANIFEST_BYTES).hexdigest()
    return {"acceptance_evidence": "NOT RUN",
            "approval_scope": "Requirements-only terminology revision; product acceptance NOT RUN.",
            "approved_at": None,
            "artifact_sha256": {"software-requirements.docx": "a" * 64},
            "baseline": BASELINE,
            "change_request": "https://github.com/zarc-labs/ZARC/issues/345",
            "manifest_sha256": digest,
            "selected_scope": None,
            "signer": None,
            "status": "PENDING"}


def root(approved=None, signature=None, tag=None):
    """A synthetic controlled snapshot with no verifier, so only this tool answers."""
    directory = tempfile.TemporaryDirectory()
    directory_path = Path(directory.name)
    (directory_path / MANIFEST).parent.mkdir(parents=True, exist_ok=True)
    (directory_path / MANIFEST).write_bytes(MANIFEST_BYTES)
    (directory_path / APPROVAL).write_text(
        json.dumps({"decision": approved or decision(), "signature": signature}, indent=2),
        encoding="utf-8")
    record = {"requirements_baseline": {"tag": tag, "tag_commit": None if tag is None else "b" * 40},
              "maintainer_approval": {"independent_review": "NOT RECORDED"}}
    (directory_path / BASELINE_RECORD).parent.mkdir(parents=True, exist_ok=True)
    (directory_path / BASELINE_RECORD).write_text(json.dumps(record), encoding="utf-8")
    (directory_path / SIGNERS).mkdir(parents=True, exist_ok=True)
    return directory, directory_path


def approved_decision():
    return decision() | {"status": "APPROVED", "signer": SIGNER, "approved_at": "2026-12-10T00:00:00Z",
                         "selected_scope": "SRS 3.0.0 terminology revision"}


class BaselineApprovalTests(unittest.TestCase):
    def test_the_signature_covers_the_verifier_canonical_bytes(self):
        self.assertEqual(canonical({"b": 1, "a": [2]}), b'{"a":[2],"b":1}')

    def test_status_names_the_three_unrecorded_acts(self):
        directory, path = root()
        self.addCleanup(directory.cleanup)
        reported = status(path)
        self.assertEqual(reported["formal_requirements_signature"], "NOT RECORDED")
        self.assertEqual(reported["independent_review"], "NOT RECORDED")
        self.assertEqual(reported["formal_freeze"], "NOT RECORDED")
        self.assertEqual(reported["product_acceptance"], "NOT RUN")
        self.assertEqual(main(["status", "--root", str(path), "--require-recorded"]), 1)

    def test_a_signed_record_is_reported_as_recorded(self):
        directory, path = root(approved=approved_decision(), signature="-----BEGIN SSH SIGNATURE-----")
        self.addCleanup(directory.cleanup)
        reported = status(path)
        self.assertEqual(reported["formal_requirements_signature"], "RECORDED")
        self.assertEqual(reported["signer"], SIGNER)

    def test_a_recorded_freeze_is_reported(self):
        directory, path = root(approved=approved_decision(), signature="s", tag="requirements-v3.0.0")
        self.addCleanup(directory.cleanup)
        self.assertEqual(status(path)["formal_freeze"], "requirements-v3.0.0")

    def test_sign_refuses_a_decision_written_for_another_manifest(self):
        directory, path = root()
        self.addCleanup(directory.cleanup)
        content = decision() | {"manifest_sha256": "0" * 64}
        (path / APPROVAL).write_text(json.dumps({"decision": content, "signature": None}),
                                     encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "another manifest"):
            sign(path, Path("key"), SIGNER, "scope")

    def test_sign_refuses_a_second_signature(self):
        directory, path = root(approved=approved_decision(), signature="existing")
        self.addCleanup(directory.cleanup)
        with self.assertRaisesRegex(ValueError, "already carries a signature"):
            sign(path, Path("key"), SIGNER, "scope")

    def test_sign_refuses_without_a_stated_scope(self):
        directory, path = root()
        self.addCleanup(directory.cleanup)
        with self.assertRaisesRegex(ValueError, "state the scope"):
            sign(path, Path("key"), SIGNER, "")

    def test_sign_refuses_a_baseline_with_no_public_key_on_file(self):
        directory, path = root()
        self.addCleanup(directory.cleanup)
        with self.assertRaisesRegex(ValueError, "no allowed-signers file"):
            sign(path, Path("key"), SIGNER, "scope")

    def test_sign_refuses_without_the_private_key(self):
        directory, path = root()
        self.addCleanup(directory.cleanup)
        (path / SIGNERS / BASELINE).write_text(
            f"{SIGNER} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExample\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "no private key"):
            sign(path, Path(directory.name, "absent-key"), SIGNER, "scope")

    def test_freeze_refuses_before_the_approval_verifies(self):
        directory, path = root()
        self.addCleanup(directory.cleanup)
        with self.assertRaisesRegex(ValueError, "does not verify"):
            freeze(path, "requirements-v3.0.0-terminology-draft.1")

    def test_the_cli_reports_a_refusal_as_two(self):
        directory, path = root()
        self.addCleanup(directory.cleanup)
        self.assertEqual(main(["freeze", "--root", str(path), "--tag", "t"]), 2)


class MissingToolTests(unittest.TestCase):
    """A host without git or OpenSSH gets a named refusal, never a traceback.

    README.md lists OpenSSH as a prerequisite and every act here also shells out to git, so
    "the tool is absent" and "git exited non-zero" are ordinary operator states. Neither was
    inside a handler: the only `except` in `main` caught ValueError, so an approval act died
    with FileNotFoundError or subprocess.CalledProcessError instead of the tool's own
    `refused: ...` contract. These cases strip PATH rather than mock the call, so the mapping
    is proved against the real failure a missing program produces.
    """

    def strip_path(self, names):
        """Restrict PATH to an empty directory and prove the named tools stop resolving."""
        empty = tempfile.TemporaryDirectory()
        self.addCleanup(empty.cleanup)
        restore = mock.patch.dict(os.environ, {"PATH": empty.name})
        restore.start()
        self.addCleanup(restore.stop)
        for name in names:
            self.assertIsNone(shutil.which(name), f"{name} still resolves on a stripped PATH")

    def signers_root(self, signature=None):
        directory, path = root(approved=approved_decision(), signature=signature)
        self.addCleanup(directory.cleanup)
        (path / SIGNERS / BASELINE).write_text(
            f"{SIGNER} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExample\n", encoding="utf-8")
        return directory, path

    def run_main(self, argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def test_status_of_a_signed_record_without_ssh_keygen_refuses_by_name(self):
        _, path = self.signers_root(signature="-----BEGIN SSH SIGNATURE-----")
        self.strip_path(("git", "ssh-keygen"))
        code, printed = self.run_main(["status", "--root", str(path)])
        self.assertEqual(code, 2, printed)
        self.assertIn("refused: ssh-keygen is not installed or not on PATH", printed)
        self.assertNotIn("Traceback", printed)

    def test_sign_without_ssh_keygen_refuses_before_writing_anything(self):
        directory, path = root()
        self.addCleanup(directory.cleanup)
        (path / SIGNERS / BASELINE).write_text(
            f"{SIGNER} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExample\n", encoding="utf-8")
        key = Path(directory.name, "delegate")
        key.write_text("a file stands in for a key; the tool is never reached\n", encoding="utf-8")
        self.strip_path(("git", "ssh-keygen"))
        code, printed = self.run_main(["sign", "--root", str(path), "--key", str(key),
                                       "--signer", SIGNER, "--scope", "SRS 3.0.0 terminology"])
        self.assertEqual(code, 2, printed)
        self.assertIn("refused: ssh-keygen is not installed or not on PATH", printed)
        self.assertIsNone(json.loads((path / APPROVAL).read_text(encoding="utf-8"))["signature"],
                          "a missing tool must not leave a half-written approval behind")

    def test_a_git_command_without_git_names_the_missing_tool(self):
        self.strip_path(("git",))
        with self.assertRaises(ValueError) as caught:
            git(Path.cwd(), "rev-parse", "HEAD")
        self.assertIsInstance(caught.exception, ValueError)
        self.assertIn("git is not installed or not on PATH", str(caught.exception))

    def test_a_non_zero_git_exit_is_a_named_refusal_not_a_subprocess_error(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # A fresh temporary directory is not a work tree, so git answers with a fatal exit.
        with self.assertRaises(ValueError) as caught:
            git(Path(directory.name), "status", "--porcelain")
        self.assertNotIsInstance(caught.exception, subprocess.CalledProcessError)
        self.assertRegex(str(caught.exception), r"git exited [1-9][0-9]* for: status")


@unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen is required to sign a baseline")
class SigningTests(unittest.TestCase):
    def setUp(self):
        self.directory, self.path = root()
        self.addCleanup(self.directory.cleanup)
        self.key = Path(self.directory.name, "delegate")
        subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-C", SIGNER, "-f", str(self.key)],
                       check=True, capture_output=True)
        public = Path(str(self.key) + ".pub").read_text(encoding="utf-8").split()
        (self.path / SIGNERS / BASELINE).write_text(
            f"{SIGNER} {public[0]} {public[1]}\n", encoding="utf-8")

    def test_sign_writes_a_signature_the_allowed_signer_accepts(self):
        written = sign(self.path, self.key, SIGNER, "SRS 3.0.0 terminology revision",
                       "2026-12-10T00:00:00Z")
        self.assertEqual(written["status"], "APPROVED")
        record = json.loads((self.path / APPROVAL).read_text(encoding="utf-8"))
        check = verify_signature(record["decision"], record["signature"], self.path / SIGNERS / BASELINE)
        self.assertEqual(check.returncode, 0)
        self.assertEqual(status(self.path)["signature_verification"], "PASS")

    def test_a_signature_for_another_principal_is_not_written(self):
        with self.assertRaisesRegex(ValueError, "does not verify"):
            sign(self.path, self.key, "someone-else", "SRS 3.0.0 terminology revision")
        record = json.loads((self.path / APPROVAL).read_text(encoding="utf-8"))
        self.assertIsNone(record["signature"])


if __name__ == "__main__":
    unittest.main()
