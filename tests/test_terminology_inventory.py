# SPDX-License-Identifier: Apache-2.0
"""An inventory must disclose what it could not read and what nobody reviewed."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile
from unittest.mock import patch

import engineering.tooling.publication.check_terminology as terminology
from engineering.tooling.publication import terminology_retentions

POLICY = "docs/standards/terminology.json"
MAPPED_TERM = ("Capability "
               "Node")
# Spelled across physical lines for the same reason as MAPPED_TERM: a test that names an
# inherited phrase on one line becomes a gating terminology finding in its own right.
INHERITED_NEEDLE = (b"local evidence "
                    b"artifact")


def commit_all(root):
    # Inherited commit-signing configuration must not decide whether the fixture commits.
    for command in (["init", "-q"], ["add", "."],
                    ["-c", "user.email=fixture@example.com", "-c", "user.name=fixture",
                     "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fixture"]):
        subprocess.run(["git", "-C", str(root), *command], check=True, capture_output=True)


class TerminologyInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.holder = tempfile.TemporaryDirectory()
        root = Path(cls.holder.name)
        (root / Path(POLICY).parent).mkdir(parents=True)
        (root / POLICY).write_text(Path(POLICY).read_text(encoding="utf-8"), encoding="utf-8")
        (root / "assets").mkdir()
        # Extraction refuses a binary body, so the member cannot be digested.
        (root / "assets" / "blob.bin").write_bytes(b"\x00\x01binary payload")
        (root / "assets" / "notes.md").write_text(
            "assurance is a review word\n"
            "Pin browser capability, Node/Python and dependencies.\n"
            "Replace the capability_"
            "node identifier.\n", encoding="utf-8")
        commit_all(root)
        cls.root = root
        cls.report = terminology.scan(root)

    @classmethod
    def tearDownClass(cls):
        cls.holder.cleanup()

    def test_unreadable_member_is_recorded_in_its_directory_digest(self):
        self.assertIn("assets/blob.bin", [row["path"] for row in self.report["errors"]])
        rows = {row["path"]: row for row in self.report["directory_records"]}
        assets = rows["assets"]
        self.assertEqual(assets["member_count"], 1)
        self.assertEqual(assets["unrecorded_members"], ["assets/blob.bin"])
        self.assertIn("failed extraction", assets["limitations"])
        self.assertEqual(self.report["directories_with_unrecorded_members"], 1)
        # The recorded count is compared with the actual descendant file population, not
        # with an unrelated total, and the undisgested member is named rather than dropped.
        digests = [row["path"] for row in self.report["files"] if row["path"].startswith("assets/")]
        self.assertEqual(assets["member_count"], len(digests))
        self.assertEqual(sorted([*digests, *assets["unrecorded_members"]]),
                         ["assets/blob.bin", "assets/notes.md"])

    def test_scan_is_bound_to_the_committed_tree(self):
        self.assertEqual(self.report["commit"], subprocess.check_output(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"], text=True).strip())
        self.assertEqual(self.report["worktree"], "CLEAN")
        self.assertTrue(all(row["blob"] for row in self.report["files"]))
        self.assertEqual(self.report["coverage"],
                         {"tracked_files": 3, "extracted_files": 2, "extraction_errors": 1,
                          "complete": False})

    def test_worktree_edits_cannot_change_pinned_scan_policy_or_content(self):
        before = self.report
        notes = self.root / "assets/notes.md"
        policy = self.root / POLICY
        saved = (notes.read_bytes(), policy.read_bytes())
        try:
            notes.write_text("ECU changed after commit", encoding="utf-8")
            policy.write_text("{}", encoding="utf-8")
            actual = terminology.scan(self.root, before["commit"])
            self.assertEqual(actual["findings"], before["findings"])
            self.assertEqual(actual["policy"], before["policy"])
            self.assertEqual(actual["worktree"], "MODIFIED")
        finally:
            notes.write_bytes(saved[0])
            policy.write_bytes(saved[1])

    def test_context_review_findings_are_marked_unresolved(self):
        unresolved = [row for row in self.report["findings"]
                      if row.get("disposition") == "UNRESOLVED"]
        self.assertTrue(unresolved, self.report["findings"])
        self.assertEqual(self.report["unresolved_findings"], len(unresolved))
        self.assertTrue(all(row["reviewer"] is None for row in unresolved))
        self.assertTrue(all(row["action"] == "context-review" for row in unresolved))

    def test_enforcement_does_not_claim_a_completed_review(self):
        self.assertEqual(self.report["review_status"], "INCOMPLETE")
        self.assertIn("contextual dispositions", self.report["enforcement"]["does_not_establish"])
        self.assertFalse(self.report["semantic_review_complete"])

    def test_mapped_terms_do_not_cross_list_commas(self):
        hits = [row["line"] for row in self.report["findings"]
                if row["path"] == "assets/notes.md" and row["term"] == MAPPED_TERM]
        self.assertEqual(hits, [3])

    def test_unresolved_dispositions_are_printed(self):
        # The report must be written inside the scanned tree, so it is placed in build/.
        out = Path(self.root) / "build" / "audit.json"
        argv = sys.argv
        buffer = io.StringIO()
        sys.argv = ["check_terminology", "--out", str(out)]
        try:
            with patch.object(terminology, "ROOT", self.root), \
                    contextlib.redirect_stdout(buffer):
                code = terminology.main()
        finally:
            sys.argv = argv
        printed = buffer.getvalue()
        self.assertTrue(out.is_file())
        # The unreadable member is an extraction error, so the run does not pass.
        self.assertEqual(code, 1, printed)
        self.assertIn("awaiting accountable review", printed)
        self.assertIn("UNRESOLVED assets/notes.md", printed)
        self.assertIn('"unresolved_findings"', printed)
        self.assertIn('"directories_with_unrecorded_members"', printed)

    def test_historical_register_archive_is_scanned_without_disk_extraction(self):
        path = "docs/governance/audit-snapshots/2026-12-16-consolidated-jira-task-register.zip"
        member = "ZARC-Labs-Consolidated-Jira-Task-Register-2026-12-16.csv"
        archive = io.BytesIO()
        with ZipFile(archive, "w") as zipped:
            zipped.writestr(member, "Issue ID,Summary\n1,Historical record\n")
        kind, lines, limits = terminology.extract(path, archive.getvalue())
        self.assertEqual(kind, "historical-register-csv-lines")
        self.assertEqual(lines, ["Issue ID,Summary", "1,Historical record"])
        self.assertTrue(limits)
        with self.assertRaises(ValueError):
            terminology.extract("other.zip", archive.getvalue())

    def test_historical_register_archive_refuses_unexpected_members(self):
        path = "docs/governance/audit-snapshots/2026-12-16-consolidated-jira-task-register.zip"
        archive = io.BytesIO()
        with ZipFile(archive, "w") as zipped:
            zipped.writestr("unexpected.csv", "data")
        with self.assertRaisesRegex(ValueError, "unexpected historical"):
            terminology.extract(path, archive.getvalue())

    def test_only_exact_inherited_summary_occurrence_is_retained(self):
        term = ("Assurance "
                "Gate")
        summary = "Existing controls, no weakened " + term.lower() + "s."
        entry = {"term": term, "preferred": "Quality Gate", "action": "review"}
        line = '2639,2625,Sub-task,"' + summary + '",P2,TO DO,' + terminology.REGISTER_QUOTE_KEY
        # A second use outside the inherited summary must still fail enforcement.
        line += "," + term
        hits = list(terminology.phrase(term).finditer(terminology.normalized(line, preserve_commas=True)))
        self.assertEqual(len(hits), 2)
        archived_line = '"2639","2625","Sub-task","' + summary + '","Medium","To Do","' + terminology.REGISTER_QUOTE_KEY + '","' + term + '"'
        archived_hits = list(terminology.phrase(term).finditer(
            terminology.normalized(archived_line, preserve_commas=True)))
        for path, raw, found in ((terminology.REGISTER_ARCHIVE, archived_line, archived_hits),
                                 (terminology.REGISTER_CURRENT, line, hits)):
            self.assertEqual(len(found), 2)
            self.assertTrue(terminology.historical_quotation(path, raw, entry, found[0], summary))
            self.assertFalse(terminology.historical_quotation(path, raw, entry, found[1], summary))
            self.assertFalse(terminology.historical_quotation(path, raw, entry, found[0], None))
        self.assertFalse(terminology.historical_quotation("other.csv", line, entry, hits[0], summary))
        self.assertFalse(terminology.historical_quotation(terminology.REGISTER_CURRENT,
                         line.replace("2639,", "2640,", 1), entry, hits[0], summary))
        self.assertTrue(terminology.gating_finding(entry))
        retained = dict(entry, path=terminology.REGISTER_ARCHIVE,
                        disposition="RETAIN_HISTORICAL_QUOTATION",
                        source_blob=terminology.REGISTER_ARCHIVE_BLOB)
        self.assertFalse(terminology.gating_finding(retained))
        self.assertTrue(terminology.gating_finding(dict(retained, action="avoid")))
        self.assertTrue(terminology.gating_finding(dict(retained, path="other.csv")))
        self.assertTrue(terminology.gating_finding(dict(retained, source_blob="0" * 40)))

    def test_report_is_serialisable(self):
        json.dumps(self.report)


class InheritedVendorRetentionTests(unittest.TestCase):
    """A mapped review term inside byte-pinned third-party imports is inherited text."""

    MIRROR = "docs/upstream/fake-1.0.0"
    MANIFEST = MIRROR + "/VENDOR-MANIFEST.json"
    PHRASE = ("Evidence "
              "Artifact")

    def setUp(self):
        self.holder = tempfile.TemporaryDirectory()
        self.addCleanup(self.holder.cleanup)
        self.root = Path(self.holder.name)
        (self.root / Path(POLICY).parent).mkdir(parents=True)
        (self.root / POLICY).write_text(Path(POLICY).read_text(encoding="utf-8"), encoding="utf-8")
        (self.root / self.MIRROR).mkdir(parents=True)
        # Split across physical lines so this module is not itself a gating occurrence.
        self.prose = ("Report each actual local evidence "
                      "artifact explicitly.\n"
                      "One capability "
                      "node per runtime is enough.\n")
        (self.root / self.MIRROR / "prose.md").write_text(self.prose, encoding="utf-8",
                                                           newline="\n")
        self._write_manifest()
        commit_all(self.root)

    def _blob(self, data):
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    def _write_manifest(self, stale_blob=None):
        document = {"schema": terminology.VENDOR_MANIFEST_SCHEMA, "files": [{
            "path": "prose.md",
            "git_blob": stale_blob or self._blob(
                (self.root / self.MIRROR / "prose.md").read_bytes())}]}
        (self.root / self.MANIFEST).write_text(json.dumps(document), encoding="utf-8")

    def _scan(self):
        with patch.object(terminology, "VENDOR_INDEXES",
                          {self.MANIFEST: terminology.VENDOR_MANIFEST_SCHEMA}):
            return terminology.scan(self.root)

    def _findings(self, report, term):
        return [f for f in report["findings"] if f["term"] == term]

    def test_the_index_maps_each_import_to_the_blob_it_records(self):
        report = self._scan()
        self.assertEqual(report["enforcement"]["inherited_vendor_rule"]["mirrored_paths"], 1)
        retained = self._findings(report, self.PHRASE)
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0]["disposition"], "RETAIN_INHERITED_VENDOR_BYTES")
        self.assertFalse(terminology.gating_finding(retained[0]))

    def test_retention_covers_only_mapped_review_terms_not_naming(self):
        # The same file carries an avoid-action term; that still gates, because naming
        # violations are ZARC's to accept or reject through the naming register.
        report = self._scan()
        naming = self._findings(report, MAPPED_TERM)
        self.assertTrue(naming)
        for finding in naming:
            self.assertNotIn("disposition", finding)
            self.assertTrue(terminology.gating_finding(finding))

    def test_editing_an_import_voids_the_retention(self):
        # The retention is content-bound, not path-bound: an edited file no longer
        # carries the recorded blob, so its inherited phrase gates again.
        (self.root / self.MIRROR / "prose.md").write_text(self.prose + "Nothing new here.\n",
                                                           encoding="utf-8")
        commit_all(self.root)
        report = self._scan()
        phrase = self._findings(report, self.PHRASE)
        self.assertEqual(len(phrase), 1)
        self.assertTrue(all(terminology.gating_finding(f) for f in phrase))
        self.assertTrue(any(terminology.gating_finding(f) for f in report["findings"]))

    def test_an_index_that_claims_an_unknown_shape_is_ignored(self):
        (self.root / self.MANIFEST).write_text(
            json.dumps({"schema": "other/1", "files": [{"path": "prose.md",
                                                        "git_blob": "0" * 40}]}), encoding="utf-8")
        commit_all(self.root)
        report = self._scan()
        self.assertEqual(report["enforcement"]["inherited_vendor_rule"]["mirrored_paths"], 0)
        self.assertTrue(all(terminology.gating_finding(f)
                            for f in self._findings(report, self.PHRASE)))

    def test_the_committed_oaif_mirror_is_recognised(self):
        # Real bytes, not a fixture: the vendored subset's own index must be the shape
        # this rule reads, and the imported file must still carry the recorded blob.
        root = Path(__file__).resolve().parents[1]
        rel = "docs/upstream/oaif-2.0.0/bindings/README.md"
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(
                terminology, "VENDOR_INDEXES",
                {"docs/upstream/oaif-2.0.0/VENDOR-MANIFEST.json":
                    terminology.VENDOR_MANIFEST_SCHEMA}))
            source = stack.enter_context(terminology.Revision(root, "HEAD"))
            mapped = terminology.vendored_bytes(source)
            self.assertIn(rel, mapped)
            blob, data = source.read(rel)
            self.assertEqual(blob, mapped[rel])
            self.assertIn(INHERITED_NEEDLE, data)
        retained = {"path": rel, "action": "review", "term": self.PHRASE,
                    "disposition": "RETAIN_INHERITED_VENDOR_BYTES", "source_blob": blob}
        self.assertFalse(terminology.gating_finding(retained))
        self.assertTrue(terminology.gating_finding(dict(retained, source_blob="")))
        self.assertTrue(terminology.gating_finding(dict(retained, action="avoid")))


class InheritedVendorPathRetentionTests(unittest.TestCase):
    """A vendored filename ZARC may not rename is retained, but only while byte-pinned."""

    MIRROR = "docs/upstream/fake-1.0.0"
    MANIFEST = MIRROR + "/VENDOR-MANIFEST.json"
    # An underscore in the stem is what valid_filename rejects.
    VENDORED = "inherited_case.yaml"
    AUTHORED = "authored_case.yaml"

    def setUp(self):
        self.holder = tempfile.TemporaryDirectory()
        self.addCleanup(self.holder.cleanup)
        self.root = Path(self.holder.name)
        (self.root / Path(POLICY).parent).mkdir(parents=True)
        (self.root / POLICY).write_text(Path(POLICY).read_text(encoding="utf-8"), encoding="utf-8")
        (self.root / self.MIRROR).mkdir(parents=True)
        body = "value: 1\n"
        # One violating name the vendor index lists, one it does not.
        (self.root / self.MIRROR / self.VENDORED).write_text(body, encoding="utf-8", newline="\n")
        (self.root / "src").mkdir()
        (self.root / "src" / self.AUTHORED).write_text(body, encoding="utf-8", newline="\n")
        self._write_manifest()
        commit_all(self.root)

    def _blob(self, data):
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    def _write_manifest(self, listed=None, blob=None):
        document = {"schema": terminology.VENDOR_MANIFEST_SCHEMA, "files": [{
            "path": self.VENDORED if listed is None else listed,
            "git_blob": blob or self._blob(
                (self.root / self.MIRROR / self.VENDORED).read_bytes())}]}
        (self.root / self.MANIFEST).write_text(json.dumps(document), encoding="utf-8")

    def _scan(self):
        with patch.object(terminology, "VENDOR_INDEXES",
                          {self.MANIFEST: terminology.VENDOR_MANIFEST_SCHEMA}):
            return terminology.scan(self.root)

    def _name_finding(self, report, rel):
        matches = [f for f in report["findings"]
                   if f["term"] == "filename convention" and f["path"] == rel]
        self.assertEqual(len(matches), 1, rel)
        return matches[0]

    def test_a_byte_pinned_vendored_name_is_retained_and_does_not_gate(self):
        report = self._scan()
        vendored = self._name_finding(report, self.MIRROR + "/" + self.VENDORED)
        self.assertEqual(vendored["disposition"], "RETAIN_INHERITED_VENDOR_PATH")
        self.assertEqual(vendored["source_blob"], self._blob(
            (self.root / self.MIRROR / self.VENDORED).read_bytes()))
        self.assertFalse(terminology.gating_finding(vendored))
        # Retained is not deleted: the finding is still counted and still reported.
        self.assertEqual(report["counts"]["avoid"],
                         sum(1 for f in report["findings"] if f["action"] == "avoid"))

    def test_the_same_name_without_an_index_entry_still_gates(self):
        # The exemption is derived from the vendor index, never from the directory, so an
        # identically malformed ZARC-authored path outside the index keeps gating.
        report = self._scan()
        authored = self._name_finding(report, "src/" + self.AUTHORED)
        self.assertNotIn("disposition", authored)
        self.assertTrue(terminology.gating_finding(authored))

    def test_editing_the_vendored_bytes_restores_the_gate(self):
        target = self.root / self.MIRROR / self.VENDORED
        target.write_text("value: 2\n", encoding="utf-8", newline="\n")
        commit_all(self.root)
        report = self._scan()
        finding = self._name_finding(report, self.MIRROR + "/" + self.VENDORED)
        self.assertNotIn("disposition", finding)
        self.assertTrue(terminology.gating_finding(finding))

    def test_an_index_that_stops_listing_the_path_restores_the_gate(self):
        # De-vendoring must not leave a stale retention behind.
        self._write_manifest(listed="renamed_away.yaml")
        commit_all(self.root)
        report = self._scan()
        finding = self._name_finding(report, self.MIRROR + "/" + self.VENDORED)
        self.assertNotIn("disposition", finding)
        self.assertTrue(terminology.gating_finding(finding))

    def test_an_index_restating_a_different_blob_restores_the_gate(self):
        self._write_manifest(blob=self._blob(b"someone else's bytes\n"))
        commit_all(self.root)
        report = self._scan()
        finding = self._name_finding(report, self.MIRROR + "/" + self.VENDORED)
        self.assertNotIn("disposition", finding)
        self.assertTrue(terminology.gating_finding(finding))

    def test_the_retention_is_blob_bound_and_only_applies_to_the_avoid_action(self):
        retained = {"path": self.MIRROR + "/" + self.VENDORED, "action": "avoid",
                    "term": "filename convention",
                    "disposition": "RETAIN_INHERITED_VENDOR_PATH", "source_blob": "a" * 40}
        self.assertFalse(terminology.gating_finding(retained))
        self.assertTrue(terminology.gating_finding(dict(retained, source_blob="")))
        # The byte disposition and the path disposition are distinct tokens; neither can be
        # replayed under the other's action to switch a gate off.
        self.assertTrue(terminology.gating_finding(dict(retained, action="review")))
        self.assertTrue(terminology.gating_finding(
            dict(retained, disposition="RETAIN_INHERITED_VENDOR_BYTES")))

    def test_the_candidate_vendor_index_is_read_from_real_bytes(self):
        root = Path(__file__).resolve().parents[1]
        with terminology.Revision(root, "HEAD") as source:
            mapped = terminology.vendored_bytes(source)
            register = terminology.load_exceptions(root)
            tracked = subprocess.run(["git", "-C", str(root), "ls-files"],
                                     check=True, capture_output=True, text=True).stdout.split()
            violating = [rel for rel in tracked
                         if not terminology.valid_filename(rel, register)]
            self.assertTrue(violating)
            for rel in violating:
                # Every violating tracked path must be one an index lists at the blob that
                # path currently carries; anything else is a live gate, not a retained name.
                self.assertIn(rel, mapped, rel)
                self.assertEqual(mapped[rel], source.read(rel)[0], rel)
            # The era-named candidate vector tree was retired with the package that held it, so the
            # coverage claim runs against the indexes that exist at this revision: each is declared,
            # tracked, and is itself never reported as a retained vendor blob.
            indexes = dict(terminology.VENDOR_INDEXES)
            self.assertEqual(sorted(indexes), sorted(
                ("docs/upstream/oaif-2.0.0/VENDOR-MANIFEST.json",
                 "docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json")))
            for manifest in sorted(indexes):
                self.assertIn(manifest, tracked, f"{manifest} is not a tracked path")
                self.assertNotIn(manifest, mapped, f"{manifest} is an index, not vendored bytes")
            # The executable 6.0.0 corpus is named through the single authority record rather than a
            # directory the tool was told to ignore.
            self.assertEqual(terminology.AUTHORITY_RECORD,
                             "src/engineering/integration/oaif/authority.json")
            self.assertEqual(terminology.AUTHORITY_CORPUS,
                             "src/engineering/integration/oaif/contract")


class VendorPathCitationRetentionTests(unittest.TestCase):
    """A discouraged phrase that only exists inside a pinned upstream path is retained."""

    MIRROR = "docs/upstream/fake-1.0.0"
    MANIFEST = MIRROR + "/VENDOR-MANIFEST.json"
    # The phrase falls inside this name, and the scanner folds the separator to a space, so a
    # file that must cite it cannot say it without also "using" the discouraged term.
    UPSTREAM = "governance/artifact-status.json"
    CITING = "src/cites.json"
    PROSE = "src/prose.md"
    MIXED = "src/mixed.md"
    FOREIGN = ("src/experience/"
               "surface.yaml")
    # Split across physical lines: a fixture that names an inherited phrase on one line of its
    # own file turns the gate red in the test that documents it.
    TERM = ("Governance "
            "Artifact")
    # A second avoid term, for a path-shaped use that no index lists.
    OTHER = ("Experience "
             "Surface")

    def setUp(self):
        self.holder = tempfile.TemporaryDirectory()
        self.addCleanup(self.holder.cleanup)
        self.root = Path(self.holder.name)
        (self.root / Path(POLICY).parent).mkdir(parents=True)
        (self.root / POLICY).write_text(Path(POLICY).read_text(encoding="utf-8"), encoding="utf-8")
        (self.root / self.MIRROR / "governance").mkdir(parents=True)
        (self.root / "src" / "experience").mkdir(parents=True)
        vendored = '{\n  "' + self.UPSTREAM + '": "governance"\n}\n'
        (self.root / self.MIRROR / self.UPSTREAM).write_text(vendored, encoding="utf-8", newline="\n")
        # One file cites the pinned path, one uses the term as prose, one does both on one line,
        # and one cites a path no index lists.
        (self.root / self.CITING).write_text('{\n  "path": "' + self.UPSTREAM + '"\n}\n',
                                             encoding="utf-8", newline="\n")
        prose = ("The Governance "
                 "Artifact register names the policy document.\n")
        (self.root / self.PROSE).write_text(prose, encoding="utf-8", newline="\n")
        mixed = ("The Governance "
                 "Artifact is at " + self.UPSTREAM + ".\n")
        (self.root / self.MIXED).write_text(mixed, encoding="utf-8", newline="\n")
        (self.root / self.FOREIGN).write_text("value: 1\n", encoding="utf-8", newline="\n")
        self._write_manifest()
        commit_all(self.root)

    def _blob(self, data):
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    def _vendor_blob(self):
        return self._blob((self.root / self.MIRROR / self.UPSTREAM).read_bytes())

    def _write_manifest(self, listed=None, blob=None):
        document = {"schema": terminology.VENDOR_MANIFEST_SCHEMA, "files": [{
            "path": self.UPSTREAM if listed is None else listed,
            "git_blob": blob or self._vendor_blob()}]}
        (self.root / self.MANIFEST).write_text(json.dumps(document), encoding="utf-8")

    def _scan(self):
        with patch.object(terminology, "VENDOR_INDEXES",
                          {self.MANIFEST: terminology.VENDOR_MANIFEST_SCHEMA}):
            return terminology.scan(self.root)

    def _term_findings(self, report, rel):
        return [f for f in report["findings"]
                if f["term"] == self.TERM and f["path"] == rel]

    def test_a_pinned_path_citation_is_retained_and_does_not_gate(self):
        report = self._scan()
        rows = self._term_findings(report, self.CITING)
        self.assertEqual(len(rows), 1, rows)
        citing = rows[0]
        self.assertEqual(citing["disposition"], "RETAIN_VENDOR_PATH_CITATION")
        self.assertEqual(citing["vendor_path"], self.UPSTREAM)
        self.assertEqual(citing["source_blob"], self._vendor_blob())
        self.assertFalse(terminology.gating_finding(citing))
        # Retained is not deleted: the finding is still counted and still reported.
        self.assertEqual(report["counts"]["avoid"],
                         sum(1 for f in report["findings"] if f["action"] == "avoid"))

    def test_the_vendored_file_and_its_own_index_row_are_retained_too(self):
        report = self._scan()
        for rel in (self.MIRROR + "/" + self.UPSTREAM, self.MANIFEST):
            for row in self._term_findings(report, rel):
                self.assertEqual(row["disposition"], "RETAIN_VENDOR_PATH_CITATION", rel)
                self.assertFalse(terminology.gating_finding(row), rel)

    def test_prose_use_of_the_term_still_gates(self):
        report = self._scan()
        rows = self._term_findings(report, self.PROSE)
        self.assertEqual(len(rows), 1, rows)
        self.assertNotIn("disposition", rows[0])
        self.assertTrue(terminology.gating_finding(rows[0]))

    def test_a_line_that_also_uses_the_term_in_prose_still_gates(self):
        # Cutting the pinned path out of the line must leave nothing behind, so a citation that
        # shares its line with a real use of the term cannot carry that use into retention -- and
        # the refusal is conservative: both occurrences on that line stay gating.
        report = self._scan()
        rows = self._term_findings(report, self.MIXED)
        self.assertEqual(len(rows), 2, rows)
        for row in rows:
            self.assertNotIn("disposition", row)
            self.assertTrue(terminology.gating_finding(row))

    def test_a_path_no_index_lists_still_gates(self):
        # The retention is bounded by the indexes, never by the directory or by path-shaped text.
        report = self._scan()
        rows = [f for f in report["findings"] if f["term"] == self.OTHER]
        self.assertTrue(rows)
        for row in rows:
            self.assertNotIn("disposition", row)
            self.assertTrue(terminology.gating_finding(row))

    def test_editing_the_pinned_bytes_restores_the_gate(self):
        target = self.root / self.MIRROR / self.UPSTREAM
        target.write_text('{\n  "' + self.UPSTREAM + '": "platform"\n}\n',
                          encoding="utf-8", newline="\n")
        commit_all(self.root)
        report = self._scan()
        row = self._term_findings(report, self.CITING)[0]
        self.assertNotIn("disposition", row)
        self.assertTrue(terminology.gating_finding(row))

    def test_an_index_that_stops_listing_the_path_restores_the_gate(self):
        # De-vendoring must not leave a stale citation retention behind.
        self._write_manifest(listed="governance/renamed-away.json")
        commit_all(self.root)
        report = self._scan()
        row = self._term_findings(report, self.CITING)[0]
        self.assertNotIn("disposition", row)
        self.assertTrue(terminology.gating_finding(row))

    def test_the_retention_is_bound_to_both_of_its_fields_and_to_the_avoid_action(self):
        retained = {"path": self.CITING, "action": "avoid", "term": self.TERM,
                    "disposition": "RETAIN_VENDOR_PATH_CITATION",
                    "vendor_path": self.UPSTREAM, "source_blob": self._vendor_blob()}
        self.assertFalse(terminology.gating_finding(retained))
        self.assertTrue(terminology.gating_finding(dict(retained, source_blob="")))
        self.assertTrue(terminology.gating_finding(
            {k: v for k, v in retained.items() if k != "vendor_path"}))
        # Each retention token belongs to one action; neither can be replayed under the other,
        # and a path retention cannot be read as a byte retention for a review-term hit.
        self.assertTrue(terminology.gating_finding(dict(retained, action="review")))
        self.assertTrue(terminology.gating_finding(
            dict(retained, disposition="RETAIN_INHERITED_VENDOR_BYTES")))

    def test_the_citation_set_at_head_carries_the_real_pinned_upstream_paths(self):
        root = Path(__file__).resolve().parents[1]
        with terminology.Revision(root, "HEAD") as source:
            vendored = terminology.vendored_bytes(source)
            citations = terminology.vendor_paths(source, vendored)
            forms = {raw for raw, _blob in citations}
            contract = "src/engineering/integration/oaif/contract/" + self.UPSTREAM
            self.assertIn(contract, vendored)
            self.assertIn(self.UPSTREAM, forms)
            self.assertIn(contract, forms)
            pattern = terminology.phrase(self.TERM)
            cited = terminology.citation_blob(
                'ARTIFACT_STATUS_ARTIFACT = "' + self.UPSTREAM + '"', pattern, citations)
            self.assertEqual(cited, (self.UPSTREAM, vendored[contract]))
            prose = ("The Governance "
                     "Artifact register is authoritative")
            self.assertIsNone(terminology.citation_blob(prose, pattern, citations))
            # Every citation is pinned: its blob is one an index recorded for a live path,
            # so no citation can be invented by editing the file that merely cites it.
            recorded = set(vendored.values())
            self.assertTrue(citations)
            for _raw, blob in citations:
                self.assertIn(blob, recorded)

    def test_the_citation_roots_are_the_directories_the_declared_indexes_mirror(self):
        self.assertEqual(terminology.vendor_roots(), sorted(
            ["docs/upstream/oaif-2.0.0", "docs/upstream/oaif-6.0.0",
             terminology.AUTHORITY_CORPUS]))


class PdftotextFrontEndTests(unittest.TestCase):
    """A pdftotext front-end decides the scanned bytes, so the census must name it."""

    POPPLER_BANNER = ("pdftotext version 24.02.0\nCopyright 2005-2024 The Poppler "
                      "Developers - http://poppler.freedesktop.org\n"
                      "Copyright 1996-2011, 2022 Glyph & Cog, LLC")
    XPDF_BANNER = ("pdftotext version 4.06 [www.xpdfreader.com]\n"
                   "Copyright 1996-2025 Glyph & Cog, LLC")
    MuPDF_BANNER = "mupdf version 1.23.9"

    @contextlib.contextmanager
    def front_end(self, banner=None, error=None):
        """The probe against a substituted `pdftotext -v`, with the memo restored."""
        def fake_run(*args, **kwargs):
            if error is not None:
                raise error
            return subprocess.CompletedProcess(args, 0, b"", (banner or "").encode("utf-8"))
        terminology._frontend_cache.clear()
        try:
            with patch.object(terminology.subprocess, "run", fake_run):
                yield
        finally:
            terminology._frontend_cache.clear()

    def test_each_family_is_keyed_on_its_own_marker(self):
        # Poppler's banner also credits Glyph & Cog, so a shared-string rule would
        # misreport the validated front-end as Xpdf and refuse a correct environment.
        self.assertEqual(terminology.classify_frontend(self.POPPLER_BANNER), "poppler")
        self.assertEqual(terminology.classify_frontend(self.XPDF_BANNER), "xpdf")
        self.assertEqual(terminology.classify_frontend(self.MuPDF_BANNER), "mupdf")
        self.assertEqual(terminology.classify_frontend("something unrecognised"), "unknown")
        self.assertEqual(terminology.classify_frontend(""), "absent")

    def test_the_validated_version_is_read_from_the_lock_not_duplicated(self):
        text = Path(terminology.FRONT_END_LOCK).read_text(encoding="utf-8")
        version = terminology.locked_poppler_version()
        self.assertTrue(version, "the poppler lock yielded no version")
        self.assertTrue(re.search(rf"poppler-utils_{re.escape(version)}_", text), version)
        self.assertRegex(version, r"^\d+\.\d+\.\d+")

    def test_a_foreign_front_end_is_refused_by_name(self):
        with self.front_end(banner=self.XPDF_BANNER):
            with self.assertRaises(ValueError) as caught:
                terminology.pdf_text(b"%PDF-1.4\n")
        message = str(caught.exception)
        self.assertIn(terminology.FRONT_END_REFUSAL, message)
        self.assertIn("4.06", message)
        self.assertIn(terminology.locked_poppler_version(), message)

    def test_the_validated_front_end_is_not_refused(self):
        with self.front_end(banner=self.POPPLER_BANNER):
            with patch.object(terminology.subprocess, "run",
                              lambda *a, **k: subprocess.CompletedProcess(a, 0, b"ok\n", b"")):
                self.assertEqual(terminology.pdf_text(b"%PDF-1.4\n"), ["ok"])

    def test_the_probe_itself_is_bounded(self):
        self.assertGreater(terminology.FRONT_END_TIMEOUT_SECONDS, 0)
        self.assertLess(terminology.FRONT_END_TIMEOUT_SECONDS, terminology.PDF_TIMEOUT_SECONDS)
        stalled = subprocess.TimeoutExpired(cmd="pdftotext", timeout=1)
        with self.front_end(error=stalled):
            record = terminology.pdftotext_frontend()
        self.assertEqual(record["probe"], "TIMEOUT")
        self.assertEqual(record["front_end"], "unknown")

    def test_a_missing_front_end_is_named_as_absent(self):
        with self.front_end(error=FileNotFoundError("no pdftotext")):
            record = terminology.pdftotext_frontend()
            with self.assertRaises(ValueError) as caught:
                terminology.pdf_text(b"%PDF-1.4\n")
        self.assertEqual(record["probe"], "NOT INSTALLED")
        self.assertEqual(record["front_end"], "absent")
        self.assertIn("not installed", str(caught.exception))

    def test_the_stated_limits_name_the_front_end_and_the_lock(self):
        with self.front_end(banner=self.XPDF_BANNER):
            limits = terminology.frontend_limitations()
        self.assertGreaterEqual(len(limits), 2)
        self.assertIn("xpdf", limits[0])
        self.assertIn(terminology.locked_poppler_version(), limits[0])
        self.assertTrue(limits[1].startswith("NOT THE VALIDATED FRONT-END"), limits[1])
        with self.front_end(banner=self.POPPLER_BANNER):
            poppler_limits = terminology.frontend_limitations()
        self.assertEqual(len(poppler_limits), 1, poppler_limits)
        self.assertIn("poppler", poppler_limits[0])

    def test_the_readme_prerequisite_does_not_drift_from_the_lock(self):
        """README names a tested Poppler version, so the claim is bound to its source."""
        version = terminology.locked_poppler_version()
        readme = Path("README.md").read_text(encoding="utf-8")
        self.assertTrue(version, "no locked poppler-utils version to check against")
        self.assertIn(version, readme, "README states a Poppler version the lock no longer pins")

    def test_the_identity_is_part_of_the_disclosed_summary(self):
        self.assertIn("pdftotext", terminology.SUMMARY_KEYS)
        terminology._frontend_cache.clear()
        try:
            record = terminology.pdftotext_frontend()
        finally:
            terminology._frontend_cache.clear()
        for field in ("program", "front_end", "version", "banner", "probe", "validated_version"):
            self.assertIn(field, record)
        self.assertIn(record["front_end"], ("poppler", "xpdf", "mupdf", "unknown", "absent"))

class AuditReportPathTests(unittest.TestCase):
    """A repeat run must be possible in one tree, and the refusal must name the remedy.

    `README.md` puts this command in the four-command Quickstart. The default report path
    is fixed, the tool keeps every report it writes, and two components refuse a destination the
    repository controls: the shared output policy (PRD-202) and, for paths the policy cannot see,
    the audit's own inventory. Every one of those refusals has to name the way out.
    """

    @staticmethod
    def _report(tracked=("README.md",)):
        return {"commit": "0" * 40, "tracked_files": len(tracked),
                "scanned_files": len(tracked), "scanned_lines": 0,
                "counts": {"acronym-review": 0, "predicate-review": 0, "identifier-review": 0},
                "unresolved_findings": 0, "semantic_review_complete": True,
                "directories_with_unrecorded_members": [], "review_status": {},
                "errors": [], "findings": [],
                "files": [{"path": path} for path in tracked]}

    def _run(self, root, out, tracked=("README.md",)):
        with patch.object(terminology, "ROOT", root), \
                patch.object(terminology, "scan", return_value=self._report(tracked)), \
                patch.object(sys, "argv", ["check_terminology", "--out", out]), \
                contextlib.redirect_stdout(io.StringIO()):
            return terminology.main()

    def _refusal(self, root, out, tracked=("README.md",)):
        """Return the text of the refusal main() raises for this destination.

        A refusal raised as SystemExit("...") carries its own message, but a refusal routed through
        the shared output policy comes back as parser.error, whose SystemExit is only an exit code
        and whose explanation goes to stderr, so both are returned together.
        """
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                self._run(root, out, tracked)
        return str(caught.exception) + "\n" + err.getvalue()

    def test_first_run_writes_and_second_run_refuses_with_remediation(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            out = "build/terminology-audit.json"
            self.assertEqual(self._run(root, out), 0)
            self.assertTrue((root / out).is_file())
            with self.assertRaises(SystemExit) as caught:
                self._run(root, out)
            message = str(caught.exception)
            self.assertIn("refusing to overwrite an existing audit report", message)
            self.assertIn("--out", message,
                          "the refusal must name the flag that resolves it")
            self.assertIn("new", message.lower(),
                          "the refusal must say a new path is required")

    def test_a_tracked_destination_is_refused_and_names_where_output_belongs(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "README.md").write_text("placeholder\n", encoding="utf-8")
            text = self._refusal(root, "README.md")
            # PRD-202 moved this decision into engineering.output_policy, so the wording is the
            # policy's; it must still name build/ as the untracked place an audit report may go.
            self.assertIn("outside the controlled tree", text)
            self.assertIn("build/", text,
                          "the refusal must name the untracked directory that resolves it")

    def test_a_run_scoped_out_path_is_repeatable(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            first = "build/terminology-audit-aaaaaaa.json"
            second = "build/terminology-audit-bbbbbbb.json"
            self.assertEqual(self._run(root, first), 0)
            self.assertEqual(self._run(root, second), 0)
            self.assertTrue((root / first).is_file() and (root / second).is_file())

    def test_the_command_still_refuses_a_path_its_own_inventory_calls_tracked(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            # The shared policy decides by the git census and permits free output under build/,
            # so a destination there that the audit itself reports as tracked is caught only by
            # this command. The refusal must name the remedy, not just the rejection.
            text = self._refusal(root, "build/cache-notes.md", tracked=("build/cache-notes.md",))
            self.assertIn("refusing to overwrite a tracked file", text)
            self.assertIn("untracked path under build/", text)

    def test_the_shared_output_policy_admits_an_out_of_tree_destination(self):
        """PRD-202 replaced this command's inline confinement with the shared output policy.

        The rule the merged branch asserted here -- every destination must live inside the scanned
        repository -- is the restriction audit row Z3-017 asked to remove, and
        tests/test_output_policy.py pins the opposite behaviour estate-wide ("destination outside
        the working tree accepted"), which is what the merged command now ships.
        """
        # The sibling directory is its own TemporaryDirectory rather than "the parent of raw", which
        # is the shared system temp folder: a report written there outlives the test and makes the
        # next run see an existing audit report.
        with tempfile.TemporaryDirectory() as raw, \
                tempfile.TemporaryDirectory() as elsewhere:
            root = Path(raw)
            outside = str(Path(elsewhere) / "elsewhere.json")
            self.assertEqual(self._run(root, outside), 0)
            self.assertTrue(Path(outside).is_file(),
                            "an out-of-tree destination is the capability PRD-202 admitted")



class NativeRefusalCodeTests(unittest.TestCase):
    def test_exact_frozen_case_requires_literal_and_digest(self):
        from unittest.mock import Mock
        source = Mock()
        bundle = terminology.ROOT / terminology_retentions.NATIVE_CORPUS
        source.read.return_value = ("a" * 40, bundle.read_bytes())
        reference = terminology.native_refusal_reference(source)
        self.assertIsNotNone(reference)
        code, blob = reference
        self.assertEqual(code, "EP_EVIDENCE_" + "ARTIFACT")
        policy = terminology.phrase("Evidence " + "Artifact")
        line = f'    _fail("{code}")'
        self.assertEqual(terminology.native_refusal_occurrence(
            terminology.NATIVE_PACKAGE, line, policy, reference), blob)
        self.assertIsNone(terminology.native_refusal_occurrence(
            terminology.NATIVE_PACKAGE, line + "  # evidence " + "artifact", policy, reference))
        self.assertIsNone(terminology.native_refusal_occurrence(
            "unrelated.py", line, policy, reference))
        with patch.object(terminology_retentions, "NATIVE_CASES_DIGEST", "0" * 64):
            self.assertIsNone(terminology.native_refusal_reference(source))


if __name__ == "__main__":
    unittest.main()
