# SPDX-License-Identifier: Apache-2.0
"""Structural gates for publication governance obligations (ZARC-STD-004, ZARC-R3-GV-05.1).

These tests exercise the controlled repository artifacts that carry the
contributor/licensing policy and the historical release identity. They fail when
a controlled file is removed, a required policy statement is stripped, a REUSE
identifier has no license text, a manifest-bound file drifts from its recorded
Git blob, or the historical 1.0.0 mapping loses ID stability or stops resolving
against the current registers. No behavior here is assumed from the artifacts;
every assertion re-reads the tree.
"""
from pathlib import Path
import csv
import hashlib
import re
import subprocess
try:  # Python 3.11 and later
    import tomllib
except ModuleNotFoundError:  # Python 3.10 ships no standard TOML reader
    tomllib = None
import unittest

ROOT = Path(__file__).resolve().parents[2]
REQ_DIR = ROOT / "docs" / "requirements" / "5.0.0"


def _read(relative: Path) -> str:
    return relative.read_text(encoding="utf-8")


class ContributionPolicyTests(unittest.TestCase):
    """ZARC-STD-004: published contributor and patent/grant policy for the
    selected distribution model, and ZARC-STD-005 separation of artifact grants."""

    def test_contributor_policy_files_are_published(self):
        for name in ("CONTRIBUTING.md", "LICENSING.md", "GOVERNANCE.md",
                     "LICENSE", "LICENSE-MIT", "REUSE.toml"):
            with self.subTest(name=name):
                self.assertTrue((ROOT / name).is_file(),
                                f"controlled policy file missing: {name}")

    def test_contributing_flow_binds_the_licensing_policy(self):
        contributing = _read(ROOT / "CONTRIBUTING.md")
        self.assertIn("LICENSING.md", contributing,
                      "contributor guidance no longer routes through the licensing policy")
        self.assertRegex(contributing.lower(), r"apache-?2\.0",
                         "contributor guidance no longer states the license grant route")

    def test_licensing_policy_covers_patent_rights_and_notices(self):
        licensing = _read(ROOT / "LICENSING.md").lower()
        self.assertIn("patent", licensing,
                      "licensing policy lost the patent-rights clearance statement")
        self.assertIn("notice", licensing,
                      "licensing policy lost the notice-retention rule")

    def test_reuse_identifiers_each_have_license_text(self):
        if tomllib is None:
            self.skipTest("Python 3.10 ships no standard TOML reader")
        data = tomllib.loads(_read(ROOT / "REUSE.toml"))
        used = set()
        for entry in data.get("annotations", []):
            declared = entry.get("SPDX-License-Identifier", "")
            for identifier in (declared if isinstance(declared, list) else [declared]):
                if identifier and identifier != "UNSPSC":
                    used.add(identifier.strip('"'))
        self.assertTrue(used, "REUSE.toml declares no SPDX identifiers")
        for identifier in sorted(used):
            with self.subTest(identifier=identifier):
                self.assertTrue((ROOT / "LICENSES" / f"{identifier}.txt").is_file(),
                                f"REUSE identifier {identifier} has no retained license text")

    def test_new_and_legacy_grants_remain_distinguishable(self):
        reuse = _read(ROOT / "REUSE.toml")
        self.assertIn('SPDX-License-Identifier = "Apache-2.0"', reuse)
        self.assertIn('SPDX-License-Identifier = "MIT"', reuse)
        mit = _read(ROOT / "LICENSE-MIT")
        apache = _read(ROOT / "LICENSE")
        self.assertIn("MIT License", mit)
        self.assertIn("Version 2.0", apache)
        self.assertNotEqual(mit, apache,
                            "the legacy MIT grant is no longer a distinct text")


class ReleaseIdentityTests(unittest.TestCase):
    """ZARC-R3-GV-05.1: stable clause IDs, compatibility impact and migration
    path with an immutable release identity for each normative change."""

    MAPPING = REQ_DIR / "mapping-1.0.0-to-5.0.0.csv"
    MANIFEST = REQ_DIR / "manifest.json"

    def _register_ids(self):
        ids = set()
        with open(REQ_DIR / "requirements.csv", newline="", encoding="utf-8-sig") as handle:
            ids.update(row["ID"] for row in csv.DictReader(handle))
        with open(REQ_DIR / "clauses.csv", newline="", encoding="utf-8-sig") as handle:
            ids.update(row["Clause_ID"] for row in csv.DictReader(handle))
        return ids

    def test_historical_mapping_is_unique_and_resolves(self):
        with open(self.MAPPING, newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), len({row["Old_ID"] for row in rows}),
                         "duplicate historical requirement identity in the mapping")
        self.assertEqual(len(rows), 267,
                         "the v1.0.0 inventory changed without a mapping update")
        current = self._register_ids()
        for row in rows:
            with self.subTest(old=row["Old_ID"]):
                self.assertRegex(row["Old_ID"], r"^ZARC-[A-Z0-9]+-\d+(\.\d+)?$")
                self.assertIn(row["Disposition"],
                              ("RETAINED_ID", "REALLOCATED", "CONSOLIDATED"))
                successors = [value for value in row["Successor_IDs"].split(";") if value.strip()]
                if row["Disposition"] == "CONSOLIDATED":
                    self.assertTrue(successors,
                                    "a consolidated obligation must name its absorbing successors")
                for successor in successors:
                    self.assertIn(successor.strip(), current,
                                  "successor identity no longer exists in the controlled registers")

    def test_clause_identities_stay_derived_from_parents(self):
        with open(REQ_DIR / "clauses.csv", newline="", encoding="utf-8-sig") as handle:
            clauses = list(csv.DictReader(handle))
        parents = {clause["Clause_ID"].rsplit(".", 1)[0] for clause in clauses}
        requirement_ids = self._register_ids()
        for parent in parents:
            self.assertIn(parent, requirement_ids, f"clause parent {parent} is not a live obligation")
        for clause in clauses:
            with self.subTest(clause=clause["Clause_ID"]):
                self.assertRegex(clause["Clause_ID"], r"^.+\.\d+$",
                                 "clause identity is not an ordered child of its parent")

    def test_manifest_binds_controlled_files_to_git_blobs(self):
        import json
        manifest = json.loads(_read(self.MANIFEST))
        bindings = manifest["controlled_file_git_blobs"]
        self.assertTrue(bindings, "the manifest stopped binding controlled files")
        for relative, blob in bindings.items():
            with self.subTest(path=relative):
                path = ROOT / relative
                self.assertTrue(path.is_file(), f"controlled file missing: {relative}")
                actual = subprocess.run(
                    ["git", "hash-object", "--", relative], cwd=ROOT,
                    capture_output=True, text=True, check=True).stdout.strip()
                self.assertEqual(actual, blob,
                                 f"{relative} drifted from its recorded release identity")

    def test_manifest_binds_publications_by_sha256(self):
        import json
        manifest = json.loads(_read(self.MANIFEST))
        for name, digest in manifest["artifact_sha256"].items():
            with self.subTest(artifact=name):
                payload = (REQ_DIR / name).read_bytes()
                self.assertEqual(hashlib.sha256(payload).hexdigest(), digest,
                                 f"publication {name} no longer matches its recorded digest")

    def test_approval_decision_stays_pending_until_signed(self):
        import json
        approval = json.loads(_read(REQ_DIR / "approval.json"))
        decision = approval["decision"]
        self.assertEqual(decision["status"], "PENDING",
                         "the approval record changed state without re-running the signers gate")


if __name__ == "__main__":
    unittest.main()
