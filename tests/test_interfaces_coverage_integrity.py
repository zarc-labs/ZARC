# SPDX-License-Identifier: Apache-2.0
"""Refuse a coverage manifest that has drifted from what the repository actually holds.

Finding H-08 was that ``interfaces/schemas/coverage-manifest.json`` published a defect record and a
per-file ``basis`` claiming ZARC-Studio had not vendored ``provider-protocol.json``. That was false at
the revision measured: the file is vendored, pinned and byte-compared by the consumer. No existing
gate caught it because the claim was prose about a digest, and the digest test in
``tests/test_interfaces_schema_package.py`` only re-derives the package digests themselves.

This module closes the part of that hole that is checkable without a network:

  * every recorded ``git_blob``, ``sha256`` and ``bytes`` is re-derived from the working tree AND from
    the committed revision, so a manifest cannot be brought in step with an unpublished edit;
  * every count in ``shared_record_types`` and ``coverage_claim`` is recomputed from the entries, and
    every entry's named ZARC producer file has to exist and name its record type;
  * a published claim that quotes an external pin has to quote the digest this repository measures for
    the file it describes;
  * if a recorded pin no longer matches the ``package_commit`` basis the manifest names, the manifest
    has to say so instead of leaving new package files silently unpinned.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "interfaces" / "schemas"
MANIFEST_PATH = PACKAGE / "coverage-manifest.json"
BRIDGE_PATH = "interfaces/schemas/studio-bridge/provider-protocol.json"
DELIVERY_PATH = "interfaces/schemas/engineering-exchange/delivery.json"
SELF_PINNED = MANIFEST_PATH.relative_to(ROOT).as_posix()
STATUSES = ("authoritative-schema-consumed", "ad-hoc-pending", "not-shared")
REVISION = re.compile(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])")


def git(*args):
    return subprocess.run(("git", "-C", str(ROOT), *args), stdin=subprocess.DEVNULL,
                          capture_output=True, check=True).stdout.decode("utf-8").strip()


def blob_of(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def row_for(manifest, path):
    rows = [row for row in manifest["published_files"] if row["path"] == path]
    assert len(rows) == 1, path
    return rows[0]


def defect_for(manifest, identifier):
    rows = [row for row in manifest["defects"] if row["id"] == identifier]
    assert len(rows) == 1, identifier
    return rows[0]


class CoverageIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cls.rows = {row["path"]: row for row in cls.manifest["published_files"]}

    def test_recorded_digests_match_the_committed_revision(self):
        for path, row in self.rows.items():
            if path in SELF_PINNED or row["git_blob"] is None:
                continue
            target = ROOT / path
            data = target.read_bytes()
            self.assertEqual(row["git_blob"], blob_of(data), path)
            self.assertEqual(row["sha256"], hashlib.sha256(data).hexdigest(), path)
            self.assertEqual(row["bytes"], len(data), path)
            # The same bytes have to be what is committed, not merely what is on disk.
            self.assertEqual(row["git_blob"], git("rev-parse", f"HEAD:{path}"),
                             path + ": the manifest pins bytes that are not committed")

    def test_every_package_file_on_disk_is_enumerated_and_pinned(self):
        on_disk = sorted(p.relative_to(ROOT).as_posix() for p in PACKAGE.rglob("*.json") if p.is_file())
        self.assertEqual(sorted(self.rows), on_disk)
        self.assertEqual(self.manifest["coverage_claim"]["published_files_in_package"], len(on_disk))

    def test_record_type_statuses_are_consistent_with_the_claimed_coverage(self):
        tally = {status: 0 for status in STATUSES}
        for row in self.rows.values():
            self.assertIn(row["status"], tally, row["path"])
            tally[row["status"]] += 1
        schemas = [row for row in self.rows.values() if row["kind"] == "record-schema"]
        consumed = [row for row in schemas if row["status"] == "authoritative-schema-consumed"]
        claim = self.manifest["coverage_claim"]
        summary = self.manifest["shared_record_types"]
        self.assertEqual(claim["published_schemas_consumed_by_studio"], len(consumed))
        self.assertEqual(summary["authoritative_schema_consumed"], len(consumed))
        self.assertEqual(claim["shared_record_types_unified"],
                         f"{summary['authoritative_schema_consumed']} of {summary['total_identified']}")

    def test_shared_record_type_counts_are_recomputed_from_their_entries(self):
        summary = self.manifest["shared_record_types"]
        entries = summary["entries"]
        types = [entry["record_type"] for entry in entries]
        self.assertEqual(len(types), len(set(types)), "a shared record type is listed twice")
        self.assertEqual(summary["ad_hoc_pending"], len(entries))
        self.assertEqual(summary["total_identified"],
                         summary["ad_hoc_pending"] + summary["authoritative_schema_consumed"])
        published = {row["record_type"] for row in self.rows.values() if row["kind"] == "record-schema"}
        self.assertFalse(published & set(types),
                         "a record type is both published and listed as an unmet shared type")

    def test_shared_record_type_producers_exist_and_name_their_record(self):
        for entry in self.manifest["shared_record_types"]["entries"]:
            for source in entry["zarc_files"]:
                path = ROOT / source
                with self.subTest(record_type=entry["record_type"], file=source):
                    self.assertTrue(path.is_file(), f"{source} is not in the working tree")
                    self.assertIn(entry["record_type"], path.read_text(encoding="utf-8"),
                                  f"{source} does not name {entry['record_type']}")

    def test_defect_records_cite_the_digests_of_the_files_they_describe(self):
        # The failure mode this refuses is a record that quotes a pin which the tree contradicts.
        bridge = row_for(self.manifest, BRIDGE_PATH)
        measured = (bridge["git_blob"], bridge["sha256"], str(bridge["bytes"]))
        for field in (bridge["basis"], defect_for(self.manifest, "IFC-DEF-006")["description"]):
            for value in measured:
                self.assertIn(value, field, f"{BRIDGE_PATH}: {value} is not quoted in the record")
            self.assertRegex(field, REVISION, "the external revision measured is not named")
            self.assertRegex(field, r"20\d{2}-\d{2}-\d{2}", "the measurement date is not named")

    def test_the_strengthened_delivery_pin_is_quoted_where_it_is_disputed(self):
        delivery = row_for(self.manifest, DELIVERY_PATH)
        text = delivery["basis"] + defect_for(self.manifest, "IFC-DEF-005")["description"]
        self.assertIn(delivery["git_blob"], text, "the strengthened blob is not quoted")
        self.assertIn(delivery["sha256"], delivery["basis"], "the strengthened sha256 is not quoted")
        self.assertIn(str(delivery["bytes"]), delivery["basis"], "the strengthened byte count is not quoted")

    def test_a_basis_that_no_longer_matches_the_published_pins_is_disclosed(self):
        basis = self.manifest["package_commit"]
        self.assertTrue(re.fullmatch(r"[0-9a-f]{40}", basis), "package_commit is not a revision")
        stale = []
        for path, row in self.rows.items():
            if path in SELF_PINNED or row["git_blob"] is None:
                continue
            try:
                at_basis = git("rev-parse", f"{basis}:{path}")
            except subprocess.CalledProcessError:
                self.fail(f"package_commit {basis} does not carry {path}")
            if at_basis != row["git_blob"]:
                stale.append((path, at_basis, row["git_blob"]))
        if not stale:
            self.assertNotIn("Basis disclosure", self.manifest["consumption_mechanism"]["refresh"])
            return
        refresh = self.manifest["consumption_mechanism"]["refresh"]
        self.assertIn("Basis disclosure", refresh, "package files moved without a basis disclosure")
        for path, at_basis, recorded in stale:
            self.assertIn(path, refresh, refresh)
            self.assertIn(at_basis, refresh, f"{path}: the basis revision is not named")
            self.assertIn(recorded, refresh, f"{path}: the new pin is not named")


if __name__ == "__main__":
    unittest.main()
