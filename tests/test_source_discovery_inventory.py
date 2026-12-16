"""Regression coverage for the reverse source-discovery inventory."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.tooling.pipeline.source_discovery_inventory import candidate_preflight, inventory


class SourceDiscoveryInventoryTests(unittest.TestCase):
    def setUp(self):
        self.entries = {path: {"mode": "100644", "kind": "blob", "git_object": "a" * 40}
                        for path in ("src/a.py", "src/b.py", "tests/test_a.py",
                                     "simulation/provider.json", "docs/design.md", ".github/workflows/verify.yml")}
        self.register = {
            "schema": "zarc.implementation-register/1", "source_commit": "b" * 40,
            "requirements_manifest_sha256": "c" * 64, "acceptance": "NOT RUN",
            "rows": [{"id": "R1", "acceptance": "NOT RUN", "candidate": {
                "paths": ["src/a.py"], "design": "docs/design.md",
                "additional_links": {"source_paths": ["src/a.py"],
                                     "test_paths": ["tests/test_a.py"],
                                     "workflow": ".github/workflows/verify.yml"}}},
                     {"id": "R1.1", "acceptance": "NOT RUN", "candidate": None}]}

    def test_includes_unlinked_and_linked_artifacts_without_promotion(self):
        report = inventory(self.register, self.entries)
        self.assertEqual(report["tracked_files"], len(self.entries))
        self.assertEqual(report["obligations"], 2)
        rows = {row["path"]: row for row in report["files"]}
        self.assertEqual(set(rows), set(self.entries))
        self.assertEqual(rows["src/a.py"]["links"]["explicit_source"], ["R1"])
        self.assertEqual(rows["src/b.py"]["link_state"], "NO_DIRECT_LINK")
        self.assertEqual(rows["simulation/provider.json"]["link_state"], "NO_DIRECT_LINK")
        self.assertEqual(rows["tests/test_a.py"]["links"]["explicit_test"], ["R1"])
        self.assertEqual(report["areas"]["src"], {"LINK_PRESENT": 1, "NO_DIRECT_LINK": 1})
        self.assertTrue(all(row["semantic_review"] == "NOT REVIEWED" for row in rows.values()))
        self.assertTrue(all(row["implementation_disposition"] == "NOT ASSESSED" for row in rows.values()))
        self.assertFalse(report["semantic_review_complete"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_invalid_identity_and_dangling_links_refused(self):
        for field in ("source_commit", "requirements_manifest_sha256", "schema", "acceptance"):
            bad = deepcopy(self.register)
            bad[field] = "invalid"
            with self.subTest(field=field), self.assertRaises(ValueError):
                inventory(bad, self.entries)
        for missing in ("src/a.py", "docs/design.md", "tests/test_a.py", ".github/workflows/verify.yml"):
            entries = dict(self.entries)
            del entries[missing]
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, "outside tracked inventory"):
                inventory(self.register, entries)

    def test_duplicate_obligations_and_invalid_git_identity_refused(self):
        duplicate = deepcopy(self.register)
        duplicate["rows"].append(deepcopy(duplicate["rows"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate obligation"):
            inventory(duplicate, self.entries)
        entries = deepcopy(self.entries)
        entries["src/b.py"]["git_object"] = "invalid"
        with self.assertRaisesRegex(ValueError, "invalid tracked object"):
            inventory(self.register, entries)

    def test_source_only_discovery_paths_are_not_silently_omitted(self):
        self.register["discovery_only"] = [{"id": "R1.1", "design": "docs/design.md",
            "source_paths": ["src/b.py"], "test_paths": [], "candidate_link": {"workflow": None}}]
        report = inventory(self.register, self.entries)
        rows = {row["path"]: row for row in report["files"]}
        self.assertEqual(rows["src/b.py"]["links"], {"discovery_source": ["R1.1"]})
        self.assertEqual(rows["src/b.py"]["semantic_review"], "NOT REVIEWED")
        self.assertEqual(rows["src/b.py"]["implementation_disposition"], "NOT ASSESSED")
        self.assertEqual(report["acceptance"], "NOT RUN")
        del self.entries["src/b.py"]
        with self.assertRaisesRegex(ValueError, "outside tracked inventory"):
            inventory(self.register, self.entries)

    def test_secondary_workflow_references_are_included(self):
        extra = self.register["rows"][0]["candidate"]["additional_links"]
        path = ".github/workflows/native.yml"
        self.entries[path] = {"mode": "100644", "kind": "blob", "git_object": "a" * 40}
        extra["workflow_test_refs"] = [{"workflow": path, "job": "native",
                                        "test_path": "tests/test_a.py",
                                        "selector": "fixture", "scope": "selected"}]
        report = inventory(self.register, self.entries)
        rows = {row["path"]: row for row in report["files"]}
        self.assertEqual(rows[path]["links"]["workflow"], ["R1"])
        self.assertEqual(rows[".github/workflows/verify.yml"]["links"]["workflow"], ["R1"])
        del self.entries[path]
        with self.assertRaisesRegex(ValueError, "outside tracked inventory"):
            inventory(self.register, self.entries)


class CandidatePreflightTests(unittest.TestCase):
    def setUp(self):
        self.paths = ("docs/design.md", "src/runtime/core/src/linked.c",
                      "src/runtime/core/include/zarc/unlinked.h",
                      "src/runtime/core/tests/test_fixture.c", ".github/workflows/current.yml")
        self.entries = {path: {"mode": "100644", "kind": "blob", "git_object": "a" * 40}
                        for path in self.paths}
        self.candidate = {"schema": 1, "links": [
            {"requirement_id": "R1", "design": self.paths[0],
             "workflow": ".github/workflows/retired.yml",
             "source_paths": [self.paths[1], "src/runtime/missing.c"],
             "test_paths": [self.paths[3]],
             "workflow_test_refs": [{"workflow": ".github/workflows/retired.yml"},
                                    {"workflow": ".github/workflows/retired.yml"},
                                    {"workflow": self.paths[4]}]},
            {"requirement_id": "R2", "design": self.paths[0],
             "workflow": self.paths[4], "source_paths": [], "test_paths": []}]}

    def test_preflight_reports_dangling_links_without_promoting_evidence(self):
        report = candidate_preflight(self.candidate, self.entries, "b" * 40)
        self.assertEqual(report["candidate_records"], 2)
        self.assertEqual(report["affected_records"], 1)
        self.assertEqual(report["missing_primary_workflow_records"], 1)
        self.assertEqual(report["missing_test_workflow_references"], 2)
        missing = {row["path"]: row["roles"] for row in report["missing_paths"]}
        self.assertEqual(missing[".github/workflows/retired.yml"],
                         {"primary_workflow": ["R1"], "test_workflow": ["R1"]})
        self.assertEqual(missing["src/runtime/missing.c"], {"source": ["R1"]})
        reverse = {row["path"]: row["explicit_source_ids"]
                   for row in report["native_runtime_artifacts"]}
        self.assertEqual(reverse, {self.paths[1]: ["R1"], self.paths[2]: []})
        self.assertEqual(report["rows"][0]["native_source_paths"], [self.paths[1]])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertFalse(report["semantic_review_complete"])
        self.assertTrue(all(row["implementation_disposition"] == "NOT ASSESSED"
                            for row in report["rows"]))

    def test_duplicate_identity_and_invalid_revision_refused(self):
        with self.assertRaises(ValueError):
            candidate_preflight(self.candidate, self.entries, "invalid")
        self.candidate["links"].append(deepcopy(self.candidate["links"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            candidate_preflight(self.candidate, self.entries, "b" * 40)


    def test_retired_workflow_remains_explicitly_open(self):
        link = self.candidate["links"][0]
        link["retired_workflow"] = link["workflow"]
        link["retired_workflow_test_refs"] = link["workflow_test_refs"]
        link["workflow"] = None
        link["workflow_test_refs"] = []
        report = candidate_preflight(self.candidate, self.entries, "b" * 40)
        self.assertEqual(report["unassigned_primary_workflow_records"], 1)
        self.assertEqual(report["missing_primary_workflow_records"], 0)
        self.assertEqual(report["missing_test_workflow_references"], 0)
        self.assertEqual(report["rows"][0]["retired_workflow_test_ref_count"], 3)
        self.assertTrue(report["rows"][0]["unassigned_primary_workflow"])
        self.assertEqual(report["acceptance"], "NOT RUN")

if __name__ == "__main__":
    unittest.main()
