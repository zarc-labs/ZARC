# SPDX-License-Identifier: Apache-2.0
"""Gate the vendored OAIF 2.0.0 subset offline, without a checkout or the network.

The claim being protected is narrow and specific: the bytes under
``docs/upstream/oaif-2.0.0/`` are the bytes the upstream integrity record
says they are at the pinned revision. These tests measure that by running the
same verifier CI runs, then show it is not vacuous by mutating a copy in a temp
directory. The committed tree is never written to.
"""

from __future__ import annotations

import io
import json
import contextlib
import shutil
import tempfile
import unittest
from pathlib import Path

from engineering.tooling.verification import oaif_vendor

ROOT = Path(__file__).resolve().parents[1]
VENDOR_DIR = ROOT / oaif_vendor.VENDOR_ROOT


def run_check(root: Path) -> tuple[int, dict]:
    """Run the offline verifier as if the repository lived at ``root``."""
    original = oaif_vendor.REPO_ROOT
    oaif_vendor.REPO_ROOT = root
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            code = oaif_vendor.check(oaif_vendor.load_pin())
    finally:
        oaif_vendor.REPO_ROOT = original
    return code, json.loads(buffer.getvalue())


class SubsetVerificationTests(unittest.TestCase):
    def test_committed_subset_verifies_offline(self):
        self.assertTrue(VENDOR_DIR.is_dir(), f"{oaif_vendor.VENDOR_ROOT} must be tracked")
        code, result = run_check(ROOT)
        self.assertEqual(result["failures"], [], "; ".join(result["failures"]))
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["files_verified"], 71)
        self.assertEqual(result["files_on_disk"], 71)
        # An integrity result is never an acceptance result.
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_vendor_manifest_is_internally_consistent(self):
        recorded = json.loads((VENDOR_DIR / "VENDOR-MANIFEST.json").read_bytes())
        self.assertEqual(recorded["file_count"], len(recorded["files"]))
        self.assertEqual(recorded["total_bytes"], sum(e["size"] for e in recorded["files"]))
        self.assertEqual([e["path"] for e in recorded["files"]],
                         sorted(e["path"] for e in recorded["files"]))
        self.assertEqual(recorded["schema"], "zarc.oaif-vendor-subset/2.0.0")


class TamperTests(unittest.TestCase):
    """The verifier must fail on the wrong bytes, not merely succeed on the right ones."""

    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "docs").mkdir()
        shutil.copy2(ROOT / "docs" / "oaif-2.0.0-candidate-pin.json",
                     tmp / "docs" / "oaif-2.0.0-candidate-pin.json")
        shutil.copytree(VENDOR_DIR, tmp / oaif_vendor.VENDOR_ROOT)
        self.root = tmp

    def _bytes(self, rel: str) -> bytes:
        return (self.root / oaif_vendor.VENDOR_ROOT / rel).read_bytes()

    def _write(self, rel: str, data: bytes) -> None:
        (self.root / oaif_vendor.VENDOR_ROOT / rel).write_bytes(data)

    def test_one_changed_byte_names_the_file(self):
        rel = "schemas/profiles.json"
        data = self._bytes(rel)
        self._write(rel, data[:-1] + bytes([data[-1] ^ 0x20]))
        code, result = run_check(self.root)
        self.assertEqual(code, 1)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any(rel in failure for failure in result["failures"]),
                        f"the tampered path is not named: {result['failures']}")

    def test_rewriting_the_integrity_record_itself_is_refused(self):
        # An edited record cannot be its own authority: the pin fixes it by two
        # independent content hashes, so widening it must trip both.
        rel = json.loads((VENDOR_DIR / "VENDOR-MANIFEST.json").read_bytes())["manifest_path"]
        record = json.loads(self._bytes(rel))
        record["files"].append({"path": "schemas/invented.schema.json",
                                "sha256": "0" * 64, "size": 2})
        record["files"].sort(key=lambda entry: entry["path"])
        self._write(rel, json.dumps(record, indent=2, sort_keys=True).encode("utf-8"))
        code, result = run_check(self.root)
        self.assertEqual(code, 1)
        joined = " ".join(result["failures"])
        self.assertIn("pinned sha256", joined)
        self.assertIn("pinned git blob identity", joined)

    def test_unrecorded_files_cannot_join_the_subset(self):
        self._write("schemas/invented.schema.json", b"{}\n")
        code, result = run_check(self.root)
        self.assertEqual(code, 1)
        self.assertTrue(any("unexpected=" in failure and "invented.schema.json" in failure
                            for failure in result["failures"]),
                        f"the extra file is not reported: {result['failures']}")

    def test_upstream_executable_code_cannot_be_smuggled_in(self):
        # The subset is declarative by policy; a vendored validator would be a second
        # implementation that could drift from the authority it claims to follow.
        (self.root / oaif_vendor.VENDOR_ROOT / "oaif").mkdir()
        source = b"def canonical(x): return x\n"
        (self.root / oaif_vendor.VENDOR_ROOT / "oaif" / "canonical.py").write_bytes(source)
        manifest = self.root / oaif_vendor.VENDOR_ROOT / "VENDOR-MANIFEST.json"
        recorded = json.loads(manifest.read_bytes())
        extra = {"path": "oaif/canonical.py", "sha256": oaif_vendor.sha256(source),
                 "size": len(source), "git_blob": oaif_vendor.blob_id(source)}
        recorded["files"] = sorted(recorded["files"] + [extra], key=lambda e: e["path"])
        recorded["file_count"] = len(recorded["files"])
        manifest.write_bytes(json.dumps(recorded, indent=2, sort_keys=True).encode("utf-8") + b"\n")
        code, result = run_check(self.root)
        self.assertEqual(code, 1)
        self.assertTrue(any(failure.startswith("oaif/canonical.py") and "must not be vendored" in failure
                            for failure in result["failures"]),
                        f"the smuggled module is not refused: {result['failures']}")


if __name__ == "__main__":
    unittest.main()
