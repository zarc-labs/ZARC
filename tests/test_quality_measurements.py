# SPDX-License-Identifier: Apache-2.0
import copy
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from engineering.tooling.evidence.quality_measurements import compare, controlled_inventory, load, snapshot


def inputs(rev="a" * 40):
    unit = {"schema": "zarc.unit-execution/1", "source_commit": rev,
            "requirements_manifest_sha256": "b" * 64, "test_outcomes": {"a": "PASS", "b": "SKIPPED"},
            "test_summary": {"PASS": 1, "SKIPPED": 1}, "trace": {
                "schema": "zarc.requirement-unit-execution/1", "source_commit": rev,
                "requirements_manifest_sha256": "b" * 64, "rows": [
                    {"requirement_id": "R1", "test_execution": [{"test_id": "a", "execution": "PASS"}]},
                    {"requirement_id": "R2", "test_execution": []}]}}
    aggregate = {"commit": rev, "workflows": [{"name": "w1", "state": "PASS"},
                                              {"name": "w2", "state": "MISSING"}]}
    return unit, aggregate


class QualityMeasurementTests(unittest.TestCase):
    def test_denominators_include_missing_and_skips(self):
        result = snapshot(*inputs())
        self.assertEqual([x["fraction"] for x in result["metrics"].values()], [0.5] * 4)
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertIn("structural coverage", result["unavailable"])

    def test_controlled_denominators_exclude_unexpected_rows(self):
        unit, aggregate = inputs()
        unit["trace"]["rows"][1]["requirement_id"] = "outside"
        aggregate["workflows"][1].update(name="unexpected", state="PASS")
        result = snapshot(unit, aggregate, inventory=({"R1", "R2", "R3"}, {"w1", "w2", "w3"}))
        self.assertEqual(result["metrics"]["linked_unit_pass"]["fraction"], 1/3)
        self.assertEqual(result["metrics"]["workflow_pass"]["fraction"], 1/3)
        self.assertEqual(result["workflow_states"], {"PASS": 1, "MISSING": 2})
        self.assertEqual(result["reconciliation"]["obligations_without_trace"], ["R2", "R3"])
        self.assertEqual(result["reconciliation"]["workflow_rows_outside_inventory"], ["unexpected"])

    def test_recorded_host_is_checked_for_controlled_trends(self):
        inventory = ({"R1", "R2"}, {"w1", "w2"})
        old_unit, old_aggregate = inputs()
        new_unit, new_aggregate = inputs("c"*40)
        old_unit["host"] = {"system": "Linux", "machine": "x86_64", "python_version": "3.12.3"}
        new_unit["host"] = dict(old_unit["host"], machine="arm64")
        result = compare(snapshot(old_unit, old_aggregate, inventory=inventory),
                         snapshot(new_unit, new_aggregate, inventory=inventory))
        self.assertIn("recorded_unit_host", result["reasons"])
        self.assertFalse(result["comparable"])

    def test_revision_inventory_uses_committed_bytes(self):
        root = Path(__file__).resolve().parents[1]
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root).decode().strip()
        manifest = subprocess.check_output(
            ["git", "show", revision + ":docs/requirements/5.0.0/manifest.json"], cwd=root)
        obligations, gates = controlled_inventory(revision, hashlib.sha256(manifest).hexdigest(), root=root)
        self.assertEqual(len(obligations), 428)
        self.assertIn("Verify architecture package", gates)
        with self.assertRaisesRegex(ValueError, "manifest mismatch"):
            controlled_inventory(revision, "0"*64, root=root)

    def test_duplicate_json_fields_are_refused(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "duplicate.json"
            path.write_text('{"nested":{"scope":1,"scope":2}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
                load(path)

    def test_comparable_trend(self):
        old = snapshot(*inputs())
        unit, aggregate = inputs("c" * 40)
        unit["test_outcomes"]["b"] = "PASS"
        unit["test_summary"] = {"PASS": 2}
        aggregate["workflows"][1]["state"] = "PASS"
        trend = compare(old, snapshot(unit, aggregate))
        self.assertTrue(trend["comparable"])
        self.assertEqual(trend["fraction_delta"]["unit_pass"], 0.5)
        self.assertEqual(trend["fraction_delta"]["workflow_pass"], 0.5)

    def test_scope_and_same_revision_refused(self):
        old = snapshot(*inputs())
        self.assertFalse(compare(old, old)["comparable"])
        new = snapshot(*inputs("c" * 40))
        for key in ("manifest", "test_ids", "selectors", "workflow_names"):
            modified = copy.deepcopy(new)
            modified[key] = None
            self.assertFalse(compare(old, modified)["comparable"])

    def test_mismatch_refused(self):
        for change in (lambda u, a: a.update(commit="x"),
                       lambda u, a: u.update(test_summary={"PASS": 2}),
                       lambda u, a: u["trace"].update(source_commit="x"),
                       lambda u, a: u["trace"]["rows"][0]["test_execution"][0].update(execution="FAIL")):
            unit, aggregate = inputs()
            change(unit, aggregate)
            with self.assertRaises(ValueError):
                snapshot(unit, aggregate)

    def test_duplicate_rows_and_invalid_states_refused(self):
        for change in (lambda u, a: a["workflows"].append(a["workflows"][0]),
                       lambda u, a: u["trace"]["rows"].append(u["trace"]["rows"][0]),
                       lambda u, a: a["workflows"][0].update(state="UNKNOWN"),
                       lambda u, a: u["test_outcomes"].update(a="UNKNOWN")):
            unit, aggregate = inputs()
            change(unit, aggregate)
            with self.assertRaises(ValueError):
                snapshot(unit, aggregate)


if __name__ == "__main__":
    unittest.main()
