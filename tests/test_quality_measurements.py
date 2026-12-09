import copy
import unittest
from engineering.tooling.evidence.quality_measurements import compare, snapshot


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
