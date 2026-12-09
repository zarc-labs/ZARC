import copy
import tempfile
import unittest
from pathlib import Path
from engineering.tooling.evidence.quality_measurements import compare, load, snapshot

OBLIGATIONS = {"R1", "R2"}
GATES = {"w1", "w2"}
ENVIRONMENT = {"python": "3.12.0", "implementation": "CPython", "platform": "Linux-6.0",
               "compiler": "gcc-12", "verification_requirements_sha256": "c" * 64}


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


def measure(rev="a" * 40):
    return snapshot(*inputs(rev), OBLIGATIONS, GATES, ENVIRONMENT)


class QualityMeasurementTests(unittest.TestCase):
    def test_denominators_include_missing_and_skips(self):
        result = measure()
        self.assertEqual([x["fraction"] for x in result["metrics"].values()], [0.5] * 4)
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertIn("structural coverage", result["unavailable"])

    def test_denominators_are_the_controlled_registers(self):
        unit, aggregate = inputs()
        result = snapshot(unit, aggregate, {"R1", "R2", "R3", "R4"}, {"w1", "w2", "w3"}, ENVIRONMENT)
        self.assertEqual(result["metrics"]["explicit_trace"]["total"], 4)
        self.assertEqual(result["metrics"]["workflow_pass"]["total"], 3)
        self.assertEqual(result["reconciliation"]["obligations_without_trace_row"], ["R3", "R4"])
        self.assertEqual(result["reconciliation"]["gates_without_result"], ["w3"])

    def test_trace_rows_outside_the_register_are_reported_not_counted(self):
        unit, aggregate = inputs()
        unit["trace"]["rows"].append({"requirement_id": "R9",
                                      "test_execution": [{"test_id": "a", "execution": "PASS"}]})
        result = snapshot(unit, aggregate, OBLIGATIONS, GATES, ENVIRONMENT)
        self.assertEqual(result["reconciliation"]["trace_rows_outside_register"], ["R9"])
        self.assertEqual(result["metrics"]["explicit_trace"]["count"], 1)

    def test_comparable_trend(self):
        old = measure()
        unit, aggregate = inputs("c" * 40)
        unit["test_outcomes"]["b"] = "PASS"
        unit["test_summary"] = {"PASS": 2}
        aggregate["workflows"][1]["state"] = "PASS"
        trend = compare(old, snapshot(unit, aggregate, OBLIGATIONS, GATES, ENVIRONMENT))
        self.assertTrue(trend["comparable"], trend["reasons"])
        self.assertEqual(trend["fraction_delta"]["unit_pass"], 0.5)
        self.assertEqual(trend["fraction_delta"]["workflow_pass"], 0.5)

    def test_environment_change_breaks_comparability(self):
        old = measure()
        other = dict(ENVIRONMENT, python="3.13.0")
        trend = compare(old, snapshot(*inputs("c" * 40), OBLIGATIONS, GATES, other))
        self.assertFalse(trend["comparable"])
        self.assertIn("environment", trend["reasons"])

    def test_scope_change_breaks_comparability(self):
        old = measure()
        trend = compare(old, snapshot(*inputs("c" * 40), OBLIGATIONS, GATES | {"w3"}, ENVIRONMENT))
        self.assertFalse(trend["comparable"])
        self.assertIn("reconciliation scope", trend["reasons"])

    def test_incomplete_environment_is_refused(self):
        with self.assertRaisesRegex(ValueError, "execution environment"):
            snapshot(*inputs(), OBLIGATIONS, GATES, {})
        with self.assertRaisesRegex(ValueError, "execution environment"):
            snapshot(*inputs(), OBLIGATIONS, GATES, dict(ENVIRONMENT, compiler=" "))

    def test_empty_controlled_inputs_are_refused(self):
        with self.assertRaisesRegex(ValueError, "controlled obligation register"):
            snapshot(*inputs(), set(), GATES, ENVIRONMENT)
        with self.assertRaisesRegex(ValueError, "expected gate inventory"):
            snapshot(*inputs(), OBLIGATIONS, set(), ENVIRONMENT)

    def test_scope_and_same_revision_refused(self):
        old = measure()
        self.assertFalse(compare(old, old)["comparable"])
        new = measure("c" * 40)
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
                snapshot(unit, aggregate, OBLIGATIONS, GATES, ENVIRONMENT)

    def test_duplicate_rows_and_invalid_states_refused(self):
        for change in (lambda u, a: a["workflows"].append(a["workflows"][0]),
                       lambda u, a: u["trace"]["rows"].append(u["trace"]["rows"][0]),
                       lambda u, a: a["workflows"][0].update(state="UNKNOWN"),
                       lambda u, a: u["test_outcomes"].update(a="UNKNOWN")):
            unit, aggregate = inputs()
            change(unit, aggregate)
            with self.assertRaises(ValueError):
                snapshot(unit, aggregate, OBLIGATIONS, GATES, ENVIRONMENT)

    def test_duplicate_json_field_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "record.json"
            path.write_text('{"commit": "a", "commit": "b"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate JSON field: commit"):
                load(path)


if __name__ == "__main__":
    unittest.main()
