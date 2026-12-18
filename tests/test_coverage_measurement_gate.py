# SPDX-License-Identifier: Apache-2.0
"""Prove the Python coverage gate measures, refuses and ratchets correctly.

coverage.py is not installed on the review host and this programme does not
install anything locally, so the real measurement is NOT MEASURED and must come
from CI. That is why this file exists: every branch that could silently turn the
gate into decoration is exercised against a stub backend, so the logic is
verified even where the number cannot be.

What is proven below: a missing coverage.py is a refusal rather than a pass or a
zero; a selection that collects or runs zero tests is refused; a non-green
selection is refused instead of averaged; an unrecorded floor is refused so
`coverage-floor.json` cannot hide a never-measured claim; the floor rises and
never falls in either write mode; a breach fails with exit 1 and still emits its
report; and the bounded test list is real rather than fictional.
"""
from __future__ import annotations

from contextlib import contextmanager
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from engineering.tooling.quality import measure_coverage as gate

ROOT = Path(__file__).resolve().parents[1]
# One tiny, offline, green module: enough to make the stub do real work without
# dragging the whole bounded set into every case.
PROBE_TESTS = ("tests.test_version_authority_reconciliation",)


class FakeCoverage:
    """The subset of the coverage.py API the gate uses, with a fixed answer.

    The signatures here must mirror the real tool: an earlier version of this fake
    accepted `json_report(output=...)`, which coverage.py has never had (the parameter
    is `outfile`), so the fake passed while every real run died with a TypeError. A
    fake that is more permissive than the tool is how an ungated gate looks green.
    """

    percent = 42.5
    nested = False
    broken = False
    with_files = False

    def __init__(self, config_file=None, data_file=None):
        self.config_file = config_file
        self.data_file = data_file
        self.started = False
        self.saved = False

    def start(self):
        self.started = True

    def stop(self):
        self.started = False

    def save(self):
        # Real coverage writes its sqlite data file here. Mirroring that keeps the
        # assertion below meaningful: the gate must keep build artefacts inside
        # build/coverage, because full-python-campaign.sh refuses a dirty tree.
        Path(self.data_file).write_bytes(b"fake-coverage-data")
        self.saved = True

    def json_report(self, morfs=None, outfile=None, **kwargs):
        # Mirror the real rejection of an unknown keyword instead of tolerating it.
        if kwargs:
            raise TypeError(f"json_report() got an unexpected keyword "
                            f"argument {sorted(kwargs)[0]!r}")
        if self.broken:
            Path(outfile).write_text(json.dumps({"totals": {"nope": 1}}), encoding="utf-8")
            return
        if self.nested:
            totals = {"totals": {"lines": {"percent_covered": self.percent,
                                           "covered_lines": 85, "num_statements": 200}}}
        else:
            totals = {"totals": {"percent_covered": self.percent,
                                 "covered_lines": 85, "num_statements": 200}}
        document = dict(totals)
        if self.with_files:
            document["meta"] = {"branch_coverage": False}
            document["files"] = {
                "src/engineering/tooling/quality/measure_coverage.py": {
                    "executed_lines": [1, 2, 3, 5], "missing_lines": [4],
                    "excluded_lines": []},
                "src/engineering/tooling/quality/check_tooling_surface.py": {
                    "executed_lines": [1], "missing_lines": [2, 3],
                    "excluded_lines": [4]},
            }
        Path(outfile).write_text(json.dumps(document), encoding="utf-8")


@contextmanager
def fake_backend(cls=FakeCoverage):
    module = type("FakeCoverageModule", (), {"Coverage": cls, "__version__": "fake-7.6.12"})
    with patch.dict(sys.modules, {"coverage": module}):
        yield module


@contextmanager
def no_backend():
    # A None entry in sys.modules makes `import coverage` raise ImportError.
    with patch.dict(sys.modules, {"coverage": None}):
        yield


def floor_file(root: Path, status="NOT MEASURED", line_floor=None) -> Path:
    path = root / "coverage-floor.json"
    path.write_text(json.dumps({"schema": gate.FLOOR_SCHEMA, "status": status,
                                "line_floor": line_floor, "history": []}), encoding="utf-8")
    return path


def measurement(percent):
    return gate.Measurement(percent=percent, covered_lines=1, num_statements=2,
                            tests_run=3, coverage_version="fake")


def run_gate(argv, **kwargs):
    """Call the real CLI, capturing its chatter, and return (exit code, stdout)."""
    out = io.StringIO()
    err = io.StringIO()
    with patch.object(sys, "stdout", out), patch.object(sys, "stderr", err):
        code = gate.main(argv, **kwargs)
    return code, out.getvalue(), err.getvalue()


class BackendAvailabilityTests(unittest.TestCase):
    def test_missing_coverage_is_a_refusal_not_a_pass(self):
        # The vacuous-gate trap: an environment without coverage.py must not be
        # able to produce a passing coverage claim.
        with no_backend(), self.assertRaises(gate.Refused) as caught:
            gate.import_coverage_module()
        self.assertIn("coverage.py is not importable", str(caught.exception))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 10.0)
            with no_backend():
                code, _, err = run_gate(["--root", str(root), "--floor", str(floor),
                                         "--report-dir", str(root / "reports")])
            self.assertEqual(code, 2)
            self.assertIn("Coverage gate refused", err)
            report = json.loads((root / "reports" / gate.GATE_JSON_NAME).read_text("utf-8"))
            self.assertEqual(report["verdict"], "REFUSED")
            self.assertIn("coverage.py", report["reason"])

    def test_pyproject_coverage_config_is_handed_to_the_tool(self):
        # The dead-config half of the finding: [tool.coverage.run] must be read.
        captured = {}

        class Recording(FakeCoverage):
            def __init__(self, config_file=None, data_file=None):
                super().__init__(config_file=config_file, data_file=data_file)
                captured["config_file"] = config_file

        with fake_backend(Recording), tempfile.TemporaryDirectory() as tmp:
            gate.measure(ROOT, PROBE_TESTS, Path(tmp))
        self.assertEqual(Path(captured["config_file"]), ROOT / "pyproject.toml")


class MeasurementTests(unittest.TestCase):
    def test_measures_line_coverage_and_writes_reports(self):
        with fake_backend(), tempfile.TemporaryDirectory() as tmp:
            reports = Path(tmp)
            result = gate.measure(ROOT, PROBE_TESTS, reports)
            self.assertEqual(result.percent, 42.5)
            self.assertEqual(result.covered_lines, 85)
            self.assertEqual(result.num_statements, 200)
            self.assertGreater(result.tests_run, 0)
            self.assertEqual(result.coverage_version, "fake-7.6.12")
            self.assertTrue((reports / gate.COVERAGE_JSON_NAME).is_file())
            self.assertTrue((reports / gate.DATA_NAME).is_file())

    def test_nested_totals_shape_is_understood(self):
        class Nested(FakeCoverage):
            nested = True

        with fake_backend(Nested), tempfile.TemporaryDirectory() as tmp:
            result = gate.measure(ROOT, PROBE_TESTS, Path(tmp))
        self.assertEqual(result.percent, 42.5)

    def test_unparsable_totals_are_refused_not_zeroed(self):
        class Broken(FakeCoverage):
            broken = True

        with fake_backend(Broken), tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(gate.Refused) as caught:
                gate.measure(ROOT, PROBE_TESTS, Path(tmp))
        self.assertIn("percent_covered", str(caught.exception))

    def test_emitted_document_is_consumable_by_the_existing_evaluators(self):
        # The anti-duplication rule: this gate produces the coverage document that
        # engineering.tooling.verification.structural_coverage_gate evaluates, in that
        # module's own shape and validated by its own validators. A second, rival
        # coverage format is the defect M-13 names.
        from engineering.tooling.verification import structural_coverage_gate as scg

        class WithFiles(FakeCoverage):
            with_files = True

        with fake_backend(WithFiles), tempfile.TemporaryDirectory() as tmp:
            reports = Path(tmp)
            gate.measure(ROOT, PROBE_TESTS, reports)
            document = json.loads((reports / gate.COVERAGE_DOCUMENT_NAME).read_text("utf-8"))
        self.assertEqual(document["schema"], gate.COVERAGE_DOCUMENT_SCHEMA)
        self.assertIs(document["meta"]["branch_coverage"], False)
        self.assertEqual(len(document["files"]), 2)
        # Each inventory survives the evaluator's own validator, and the recorded
        # hash is the shared canonical digest, so a plan can pin this document.
        carried = document.pop("sha256")
        self.assertEqual(scg.digest(document), carried)
        for row in document["files"].values():
            for key in ("executed_lines", "missing_lines", "excluded_lines"):
                self.assertEqual(sorted(scg.lines(row[key])), row[key])

    def test_a_report_without_a_file_inventory_writes_no_document(self):
        # A totals-only report cannot support a scoped verdict; the gate must not
        # invent an empty one that reads as full coverage.
        with fake_backend(), tempfile.TemporaryDirectory() as tmp:
            reports = Path(tmp)
            gate.measure(ROOT, PROBE_TESTS, reports)
            self.assertFalse((reports / gate.COVERAGE_DOCUMENT_NAME).exists())

    def test_the_fake_backend_is_not_more_permissive_than_coverage_py(self):
        # Positive control on the control itself: calling the fake the way the real
        # tool is not callable must fail, or this file re-hides the output=/outfile bug.
        with tempfile.TemporaryDirectory() as tmp:
            fake = FakeCoverage()
            with self.assertRaises(TypeError):
                fake.json_report(output=str(Path(tmp) / "nope.json"))

    def test_unloadable_selected_module_is_refused(self):
        with self.assertRaises(gate.Refused) as caught:
            gate.collect_suite(("tests.not_a_real_module_name",))
        self.assertIn("cannot be imported", str(caught.exception))

    def test_collecting_zero_cases_is_refused(self):
        # A module that imports but holds no TestCase is the silent-pass case.
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "empty_selection_pkg"
            package.mkdir()
            (package / "__init__.py").write_text("", encoding="utf-8")
            (package / "test_nocases.py").write_text("VALUE = 1\n", encoding="utf-8")
            sys.path.insert(0, tmp)
            try:
                with self.assertRaises(gate.Refused) as caught:
                    gate.collect_suite(("empty_selection_pkg.test_nocases",))
            finally:
                sys.path.remove(tmp)
        self.assertIn("zero tests", str(caught.exception))

    def test_a_red_selection_is_not_averaged_into_a_result(self):
        # Failing tests would otherwise contribute a partial measurement that reads
        # as a coverage number.
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "red_selection_pkg"
            package.mkdir()
            (package / "__init__.py").write_text("", encoding="utf-8")
            (package / "test_fails.py").write_text(
                "import unittest\n\n\nclass Red(unittest.TestCase):\n"
                "    def test_fails(self):\n        self.assertTrue(False)\n",
                encoding="utf-8")
            sys.path.insert(0, tmp)
            try:
                with fake_backend():
                    with self.assertRaises(gate.Refused) as caught:
                        gate.measure(ROOT, ("red_selection_pkg.test_fails",), Path(tmp))
            finally:
                sys.path.remove(tmp)
        self.assertIn("not green", str(caught.exception))


class FloorAndRatchetTests(unittest.TestCase):
    def test_unmeasured_floor_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = floor_file(Path(tmp))
            with self.assertRaises(gate.Refused):
                gate.decide(gate.load_floor(path), measurement(70.0))

    def test_unknown_schema_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "floor.json"
            path.write_text(json.dumps({"schema": "other/1"}), encoding="utf-8")
            with self.assertRaises(gate.Refused):
                gate.load_floor(path)

    def test_floor_breach_fails_and_emits_its_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 80.0)
            code, out, _ = run_gate(["--assume-percent", "79.999", "--root", str(root),
                                     "--floor", str(floor), "--report-dir", str(root / "r")])
            self.assertEqual(code, 1)
            report = json.loads((root / "r" / gate.GATE_JSON_NAME).read_text("utf-8"))
            self.assertEqual(report["verdict"], "FAIL")
            self.assertEqual(report["measurement_source"], "assumed")
            self.assertEqual(report["floor"]["floor_percent"], 80.0)
            self.assertEqual(report["selected_test_modules"], list(gate.SELECTED_TESTS))
            self.assertTrue(report["floor"]["breaches_floor"])

    def test_at_floor_passes_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 55.3)
            before = floor.read_text("utf-8")
            code, _, _ = run_gate(["--assume-percent", "55.3", "--root", str(root),
                                   "--floor", str(floor), "--report-dir", str(root / "r")])
            self.assertEqual(code, 0)
            self.assertEqual(floor.read_text("utf-8"), before,
                             "a plain check must never move the floor")

    def test_ratchet_only_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            floor = floor_file(Path(tmp), "MEASURED", 30.0)
            outcome = gate.ratchet(floor, gate.load_floor(floor), measurement(61.27), "ratchet")
            self.assertTrue(outcome["changed"])
            self.assertEqual(json.loads(floor.read_text("utf-8"))["line_floor"], 61.3)
            again = gate.ratchet(floor, gate.load_floor(floor), measurement(12.0), "ratchet")
            self.assertFalse(again["changed"], "a lower measurement must not rewrite the floor")
            self.assertEqual(json.loads(floor.read_text("utf-8"))["line_floor"], 61.3)

    def test_bootstrap_only_fills_an_unrecorded_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            floor = floor_file(Path(tmp))
            gate.ratchet(floor, gate.load_floor(floor), measurement(33.34), "bootstrap")
            written = json.loads(floor.read_text("utf-8"))
            self.assertEqual(written["status"], "MEASURED")
            self.assertEqual(written["line_floor"], 33.3)
            self.assertEqual(len(written["history"]), 1)
            self.assertEqual(written["history"][0]["tests_run"], 3)
            with self.assertRaises(gate.Refused):
                gate.ratchet(floor, gate.load_floor(floor), measurement(90.0), "bootstrap")

    def test_shipped_floor_makes_no_claim(self):
        document = json.loads((ROOT / gate.FLOOR_REL).read_text(encoding="utf-8"))
        self.assertEqual(document["schema"], gate.FLOOR_SCHEMA)
        self.assertEqual(document["status"], "NOT MEASURED")
        self.assertIsNone(document["line_floor"])
        self.assertEqual(document["history"], [])
        self.assertEqual(document["measurement"]["python_line_percent"], "NOT MEASURED")

    def test_assumed_percent_cannot_write_the_floor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 10.0)
            before = floor.read_text("utf-8")
            code, _, err = run_gate(["--assume-percent", "99.0", "--ratchet", "--root", str(root),
                                     "--floor", str(floor), "--report-dir", str(root / "r")])
            self.assertEqual(code, 2)
            self.assertIn("never writes the floor", err)
            self.assertEqual(floor.read_text("utf-8"), before)


class BoundedSelectionTests(unittest.TestCase):
    """The gate is a claim about named modules, so the names must be real."""

    def test_selected_modules_exist_and_are_importable(self):
        self.assertGreaterEqual(len(gate.SELECTED_TESTS), 8)
        self.assertEqual(list(gate.SELECTED_TESTS), sorted(gate.SELECTED_TESTS),
                         "the bounded set is kept sorted so a diff shows what widened it")
        for name in gate.SELECTED_TESTS:
            with self.subTest(module=name):
                self.assertTrue(name.startswith("tests.test_"), name)
                path = ROOT / (name.replace(".", "/") + ".py")
                self.assertTrue(path.is_file(), f"{name} has no file at {path}")
        with fake_backend():
            suite = gate.collect_suite(gate.SELECTED_TESTS)
        self.assertGreater(suite.countTestCases(), 20,
                           "the bounded set collected almost nothing; a floor on it is noise")

    def test_floor_file_points_at_the_selection_it_describes(self):
        document = json.loads((ROOT / gate.FLOOR_REL).read_text(encoding="utf-8"))
        self.assertEqual(document["selected_test_modules"],
                         "engineering.tooling.quality.measure_coverage.SELECTED_TESTS")


if __name__ == "__main__":
    unittest.main()
