# SPDX-License-Identifier: Apache-2.0
"""Prove the Python coverage gate measures, refuses and ratchets correctly.

The accepted measurement is NOT MEASURED as a floor and must come from the admitted
environment, because that is the one whose coverage.py version is pinned in
`.github/dependencies/verification-requirements.txt`; a number measured on whatever
version a host happens to have is not the number the floor claims. That is why this
file exists: every branch that could silently turn the gate into decoration is
exercised against a stub backend, so the logic is verified even where the number
cannot be.

What is proven below: a missing coverage.py is a refusal rather than a pass or a
zero; a selection that collects or runs zero tests is refused; a non-green
selection is refused instead of averaged; an unrecorded floor is refused so
`coverage-floor.json` cannot hide a never-measured claim; the floor rises and
never falls in either write mode; a breach fails with exit 1 on both the assumed
and the measured path and still emits its report; every recorded floor carries
the revision, toolchain, numerator, denominator and skip count that produced it
while the native gcov scope stays NOT MEASURED; the recorded execution counts are read
back as a floor and a ceiling, so a selection that runs fewer tests or skips more than
the admitted measurement did is refused while an assumed percentage and a file with no
execution record report *not assessed* rather than inventing a comparison; and the
admitted workflow leg that runs this gate is pinned so it cannot be deleted into
silence.

The bounded test list is real rather than fictional, and it is exercised here only
through the probe module: the gate's own arithmetic is what this file tests, while
the number the list produces is a CI result.
"""
from __future__ import annotations

from contextlib import contextmanager
import io
import json
from pathlib import Path
import platform
import re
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


def floor_file(root: Path, status="NOT MEASURED", line_floor=None,
               tests_run=None, skipped=None) -> Path:
    """Write a floor file for a test to judge.

    `tests_run`/`skipped` are the execution counts the gate compares later runs against.
    Omitting them reproduces a file that carries no execution record, which the gate must
    report as not assessed rather than as satisfied.
    """
    path = root / "coverage-floor.json"
    document = {"schema": gate.FLOOR_SCHEMA, "status": status,
                "line_floor": line_floor, "history": []}
    if tests_run is not None or skipped is not None:
        document["measurement"] = {"python_provenance": {
            "tests_run": 0 if tests_run is None else tests_run,
            "skipped": 0 if skipped is None else skipped}}
    path.write_text(json.dumps(document), encoding="utf-8")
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

    def test_the_refusal_names_the_ungreen_case(self):
        # The gate swallows the runner's output on purpose, so a refusal that only counts
        # errors leaves a CI reader to re-run the whole selection to find the culprit.
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "named_failure_pkg"
            package.mkdir()
            (package / "__init__.py").write_text("", encoding="utf-8")
            (package / "test_named.py").write_text(
                "import unittest\n\n\nclass Named(unittest.TestCase):\n"
                "    def test_breaks(self):\n        raise RuntimeError('boom')\n",
                encoding="utf-8")
            sys.path.insert(0, tmp)
            try:
                with fake_backend():
                    with self.assertRaises(gate.Refused) as caught:
                        gate.measure(ROOT, ("named_failure_pkg.test_named",), Path(tmp))
            finally:
                sys.path.remove(tmp)
        self.assertIn("named_failure_pkg.test_named.Named.test_breaks",
                      str(caught.exception))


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
            self.assertEqual(json.loads(floor.read_text("utf-8"))["line_floor"], 61.2,
                             "a ratchet records the step the measurement reached, not the nearest one")
            again = gate.ratchet(floor, gate.load_floor(floor), measurement(12.0), "ratchet")
            self.assertFalse(again["changed"], "a lower measurement must not rewrite the floor")
            self.assertEqual(json.loads(floor.read_text("utf-8"))["line_floor"], 61.2)

    def test_a_floor_never_rises_above_what_was_measured(self):
        # A floor is a claim of achievement, so the step it records is the one it reached.
        # Rounding to the nearest step published 61.3 from 61.27, and the next --check of
        # the same unchanged tree then reported a regression no change had caused.
        for percent, want in ((61.27, 61.2), (61.29999, 61.2), (61.3, 61.3), (12.04, 12.0)):
            with tempfile.TemporaryDirectory() as tmp:
                floor = floor_file(Path(tmp), "MEASURED", 1.0)
                gate.ratchet(floor, gate.load_floor(floor), measurement(percent), "ratchet")
                written = json.loads(floor.read_text("utf-8"))["line_floor"]
                self.assertEqual(written, want, f"{percent} recorded {written}")
                self.assertLessEqual(written, percent, f"floor {written} exceeds measurement {percent}")
                verdict = gate.decide(gate.load_floor(floor), measurement(percent))
                self.assertFalse(verdict["breaches_floor"],
                                 f"the same tree reports a breach against the floor this ratchet wrote")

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

    def test_shipped_floor_claims_only_its_admitted_measurement(self):
        """The committed floor may state nothing beyond the run that measured it.

        Written while the file said NOT MEASURED, when the only honest claim was absence.
        Issue #1663 admitted a measurement, so the pin moved with the fact rather than
        being dropped: every value must still be re-derivable from the artifact the gate
        itself produced, and nothing may claim a native figure, a review or an approval.
        """
        document = json.loads((ROOT / gate.FLOOR_REL).read_text(encoding="utf-8"))
        self.assertEqual(document["schema"], gate.FLOOR_SCHEMA)
        self.assertEqual(document["status"], "MEASURED")
        history = document["history"]
        self.assertEqual(len(history), 1, "one bootstrap entry is the whole adoption record")
        entry, provenance = history[0], document["measurement"]["python_provenance"]
        floor = document["line_floor"]
        self.assertIsInstance(floor, float)
        # The floor is the step the measurement reached, never a round-up of it.
        self.assertEqual(floor, gate.floor_step(entry["measured_percent"]))
        self.assertLessEqual(floor, entry["measured_percent"],
                             "a floor above its own measurement would make the next honest run red")
        self.assertGreater(entry["covered_lines"], 0)
        self.assertEqual(entry["tests_run"], provenance["tests_run"])
        self.assertEqual(entry["skipped"], 0, "a skipped selection is not a coverage baseline")
        self.assertEqual(entry["mode"], "bootstrap")
        # The provenance must name the admitted environment, not a developer host.
        self.assertEqual(provenance["runner_platform"], "Linux-x86_64")
        pinned = re.search(r"^coverage==([0-9.]+)",
                           (ROOT / ".github/dependencies/verification-requirements.txt").read_text("utf-8"),
                           re.M).group(1)
        self.assertEqual(provenance["coverage_version"], pinned,
                         "the floor was measured with a coverage.py other than the locked one")
        self.assertGreaterEqual(provenance["selected_test_modules"], 1)
        # A Python line floor says nothing about native coverage or about review.
        self.assertEqual(document["measurement"]["native_gcov_percent"], "NOT MEASURED")
        self.assertNotIn("reviewer", document)
        self.assertNotIn("approved", document)

    def test_the_floor_reason_cannot_disagree_with_the_status(self):
        """The live prose field must agree with the machine field beside it.

        `reason` claimed "No number is recorded because no accepted measurement exists"
        and "While line_floor is null ..." after adoption_2026_12_24 had put 2.6 and
        MEASURED in the same file, and commit e0f7a06ed edited this very field to satisfy
        the terminology gate without removing the false claim. The rule is directional, so
        it fails over the pre-rewording file: a recorded floor may not describe absence.
        A rewording supersedes the old claim, it does not erase it -- the superseded text
        has to survive as a dated sibling.
        """
        document = json.loads((ROOT / gate.FLOOR_REL).read_text(encoding="utf-8"))
        measurement = document["measurement"]
        reason = measurement["reason"]
        status = document["status"]
        absence_claims = ("no number is recorded", "no accepted measurement exists",
                          "line_floor is null", "while this file says NOT MEASURED")
        if status == "MEASURED":
            recorded = document["line_floor"]
            self.assertIsNotNone(recorded, "status MEASURED with a null floor contradicts itself")
            for claim in absence_claims:
                self.assertNotIn(claim, reason.lower(),
                                 f"status MEASURED at floor {recorded} while reason still says {claim!r}")
            self.assertIn(f"{recorded}", reason,
                          "reason must describe the floor this file actually records")
            self.assertIn("SELECTED_TESTS", reason,
                          "a scoped measurement must stay stated as scoped")
        else:
            self.assertEqual(status, "NOT MEASURED", f"unknown status {status!r}")
            self.assertIsNone(document["line_floor"],
                              "an unrecorded floor cannot carry a number either way")
        dated = [key for key in measurement
                 if re.match(r"^reason_before_.+_\d{4}_\d{2}_\d{2}$", key)]
        self.assertEqual(len(dated), 1, f"expected one dated superseded reason, found {dated}")
        superseded = measurement[dated[0]]
        self.assertTrue(any(claim in superseded.lower() for claim in absence_claims),
                        f"{dated[0]} does not preserve the claim the rewording replaced")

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

    def test_a_measured_regression_exits_nonzero(self):
        # The ratchet's refusal path through the measurement branch rather than through
        # --assume-percent: coverage.py reports less than the committed floor, so the
        # admitted leg must fail. This is the case the issue asks the gate to refuse.
        # The selection is narrowed to the probe module because this case is about the
        # verdict a measurement earns, not about which modules are named: running the
        # whole bounded set here would make one unit test cost the full suite's minutes.
        with fake_backend(), patch.object(gate, "SELECTED_TESTS", PROBE_TESTS), \
                tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 80.0)
            before = floor.read_text("utf-8")
            code, _, _ = run_gate(["--check", "--root", str(ROOT), "--floor", str(floor),
                                   "--report-dir", str(root / "r")])
            self.assertEqual(code, 1, "a measured drop below the floor must not exit clean")
            report = json.loads((root / "r" / gate.GATE_JSON_NAME).read_text("utf-8"))
            self.assertEqual(report["verdict"], "FAIL")
            self.assertEqual(report["measurement_source"], "coverage.py")
            self.assertEqual(report["measurement"]["covered_lines"], 85)
            self.assertEqual(report["measurement"]["num_statements"], 200)
            self.assertEqual(floor.read_text("utf-8"), before,
                             "a failing measurement never rewrites the floor")

    def test_check_is_the_default_and_names_the_same_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 50.0)
            explicit = run_gate(["--check", "--assume-percent", "75.0", "--root", str(root),
                                 "--floor", str(floor), "--report-dir", str(root / "a")])
            default = run_gate(["--assume-percent", "75.0", "--root", str(root),
                               "--floor", str(floor), "--report-dir", str(root / "b")])
            self.assertEqual(explicit[0], default[0])
            for folder in ("a", "b"):
                report = json.loads((root / folder / gate.GATE_JSON_NAME).read_text("utf-8"))
                self.assertEqual(report["verdict"], "PASS")
                self.assertFalse(report["floor_write"]["changed"])

    def test_a_write_mode_named_next_to_check_is_refused(self):
        # Ambiguity about whether the caller wants a read or a write is not resolved by
        # precedence; guessing which one was meant is how a floor moves unintentionally.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 50.0)
            before = floor.read_text("utf-8")
            for flag in ("--bootstrap", "--ratchet"):
                with self.subTest(flag=flag):
                    code, _, err = run_gate(["--check", flag, "--assume-percent", "75.0",
                                             "--root", str(root), "--floor", str(floor),
                                             "--report-dir", str(root / "r")])
                    self.assertEqual(code, 2)
                    self.assertIn("cannot be combined", err)
                    self.assertEqual(floor.read_text("utf-8"), before)


class ExecutionFloorTests(unittest.TestCase):
    """The selection's own counts are asserted, not merely collected.

    `measure()` has always returned `tests_run` and `skipped` and `ratchet()` has always
    written them into the floor file; nothing read them back, so a run of the named
    selection that executed one test, or skipped most of it, produced the same kind of
    green verdict as a run of the whole set. Nothing below claims coverage improved: the
    measured bootstrap floor is what it is. These cases close the other direction, where
    a suite that stopped seeing its own code was indistinguishable from one that ran.
    """

    def test_running_fewer_tests_than_the_floor_records_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            floor = floor_file(Path(tmp), "MEASURED", 10.0, tests_run=4, skipped=0)
            with self.assertRaises(gate.Refused) as caught:
                gate.decide(gate.load_floor(floor), measurement(70.0))
            self.assertIn("executed 3 tests against an execution floor of 4",
                          str(caught.exception))

    def test_skipping_more_than_the_floor_records_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            floor = floor_file(Path(tmp), "MEASURED", 10.0, tests_run=3, skipped=0)
            extra_skip = gate.Measurement(percent=70.0, covered_lines=1, num_statements=2,
                                          tests_run=3, skipped=1, coverage_version="fake")
            with self.assertRaises(gate.Refused) as caught:
                gate.decide(gate.load_floor(floor), extra_skip)
            self.assertIn("skipped 1 tests against the skip ceiling of 0",
                          str(caught.exception))

    def test_the_recorded_execution_is_a_boundary_not_a_breach(self):
        # A floor is a minimum and a ceiling is a maximum, so equality satisfies both.
        with tempfile.TemporaryDirectory() as tmp:
            floor = floor_file(Path(tmp), "MEASURED", 10.0, tests_run=3, skipped=0)
            verdict = gate.decide(gate.load_floor(floor), measurement(70.0))
            self.assertEqual(verdict["execution"],
                             {"assessed": True, "satisfied": True, "tests_run_floor": 3,
                              "tests_run_measured": 3, "skipped_ceiling": 0,
                              "skipped_measured": 0})

    def test_a_floor_without_an_execution_record_is_not_assessed(self):
        # Defaulting the comparison to zero would turn an old file into a passed test it
        # never authorised, so the gate reports the absence instead.
        with tempfile.TemporaryDirectory() as tmp:
            floor = floor_file(Path(tmp), "MEASURED", 10.0)
            verdict = gate.decide(gate.load_floor(floor), measurement(70.0))
            self.assertFalse(verdict["execution"]["assessed"])
            self.assertIn("no tests_run/skipped provenance", verdict["execution"]["reason"])

    def test_a_non_numeric_execution_record_is_refused_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "coverage-floor.json"
            path.write_text(json.dumps({"schema": gate.FLOOR_SCHEMA, "status": "MEASURED",
                                        "line_floor": 10.0, "history": [],
                                        "measurement": {"python_provenance":
                                                        {"tests_run": "many",
                                                         "skipped": 0}}}), encoding="utf-8")
            with self.assertRaises(gate.Refused) as caught:
                gate.recorded_execution(gate.load_floor(path))
            self.assertIn("non-numeric", str(caught.exception))

    def test_an_assumed_percentage_asserts_no_execution(self):
        # --assume-percent runs nothing at all: its zero counts describe a tool the caller
        # chose not to invoke, so they cannot evidence a shrunk selection either way.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 10.0, tests_run=9999, skipped=0)
            before = floor.read_text("utf-8")
            code, _, _ = run_gate(["--assume-percent", "70.0", "--root", str(root),
                                   "--floor", str(floor), "--report-dir", str(root / "r")])
            self.assertEqual(code, 0, "an assumed number is judged on the percentage alone")
            report = json.loads((root / "r" / gate.GATE_JSON_NAME).read_text("utf-8"))
            self.assertFalse(report["floor"]["execution"]["assessed"])
            self.assertIn("--assume-percent", report["floor"]["execution"]["reason"])
            self.assertEqual(floor.read_text("utf-8"), before)

    def test_the_cli_refuses_a_selection_that_stopped_running(self):
        # The end-to-end shape of the trap: the percentage clears the floor comfortably and
        # the run still fails, because the measurement was taken over less suite than the
        # floor's own record admits.
        with fake_backend(), patch.object(gate, "SELECTED_TESTS", PROBE_TESTS), \
                tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 10.0, tests_run=9999, skipped=0)
            code, _, err = run_gate(["--check", "--root", str(ROOT), "--floor", str(floor),
                                     "--report-dir", str(root / "r")])
            self.assertEqual(code, 2)
            self.assertIn("execution floor", err)
            report = json.loads((root / "r" / gate.GATE_JSON_NAME).read_text("utf-8"))
            self.assertEqual(report["verdict"], "REFUSED")
            self.assertIn("execution floor", report["reason"])

    def test_the_cli_passes_a_selection_that_ran_at_least_its_record(self):
        with fake_backend(), patch.object(gate, "SELECTED_TESTS", PROBE_TESTS), \
                tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root, "MEASURED", 10.0, tests_run=1, skipped=0)
            code, _, _ = run_gate(["--check", "--root", str(ROOT), "--floor", str(floor),
                                   "--report-dir", str(root / "r")])
            self.assertEqual(code, 0)
            report = json.loads((root / "r" / gate.GATE_JSON_NAME).read_text("utf-8"))
            self.assertTrue(report["floor"]["execution"]["assessed"])
            self.assertGreaterEqual(report["measurement"]["tests_run"], 1)

    def test_the_shipped_floor_carries_the_counts_this_gate_now_asserts(self):
        # Turning the counts into assertions only means something if the committed file
        # actually records them; a silent absence would make every admitted run "not
        # assessed" and the new code decoration.
        document = json.loads((ROOT / gate.FLOOR_REL).read_text(encoding="utf-8"))
        recorded = gate.recorded_execution(document)
        self.assertIsNotNone(recorded, "the shipped floor records no execution counts")
        self.assertGreater(recorded["tests_run"], 0)
        self.assertEqual(recorded["skipped"], 0,
                         "the admitted measurement ran with nothing skipped, so a later "
                         "skip is a difference the gate has to see")


class MeasurementProvenanceTests(unittest.TestCase):
    """A floor without the revision and toolchain that produced it is not evidence."""

    def test_the_revision_resolves_to_a_full_commit(self):
        value = gate.resolve_revision(ROOT)
        self.assertEqual(len(value), 40, f"expected a full commit, got {value!r}")
        self.assertTrue(all(c in "0123456789abcdef" for c in value))

    def test_an_unreadable_revision_is_unknown_rather_than_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(gate.resolve_revision(Path(tmp)), "unknown")

    def test_the_measurement_carries_its_environment(self):
        with fake_backend(), tempfile.TemporaryDirectory() as tmp:
            result = gate.measure(ROOT, PROBE_TESTS, Path(tmp))
        self.assertEqual(result.revision, gate.resolve_revision(ROOT))
        self.assertEqual(result.python_version, platform.python_version())
        self.assertEqual(result.runner_platform,
                         f"{platform.system()}-{platform.machine()}")
        self.assertEqual(result.skipped, 0)

    def test_a_bootstrap_records_the_measurement_provenance(self):
        # DoD for #1663: the record carries numerator, denominator, toolchain, exact
        # commit and counts of skips, not just a bare percentage.
        with fake_backend(), tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            floor = floor_file(root)
            measured = gate.Measurement(percent=61.27, covered_lines=85, num_statements=200,
                                        tests_run=143, coverage_version="7.16.2", skipped=3,
                                        revision="a" * 40, python_version="3.12.11",
                                        runner_platform="Linux-x86_64")
            outcome = gate.ratchet(floor, gate.load_floor(floor), measured, "bootstrap")
            self.assertTrue(outcome["changed"])
            written = json.loads(floor.read_text("utf-8"))
        entry = written["history"][-1]
        self.assertEqual(entry["line_floor"], 61.2, "the recorded floor is the step it measured")
        self.assertLessEqual(entry["line_floor"], 61.27,
                             "no recorded floor may exceed the measurement that produced it")
        for key, want in (("covered_lines", 85), ("num_statements", 200), ("skipped", 3),
                          ("revision", "a" * 40), ("python_version", "3.12.11"),
                          ("runner_platform", "Linux-x86_64"), ("coverage_version", "7.16.2")):
            self.assertEqual(entry[key], want, f"history lost {key}")
        self.assertEqual(written["measurement"]["python_line_percent"], 61.27)
        self.assertEqual(written["measurement"]["python_provenance"]["revision"], "a" * 40)

    def test_recording_python_coverage_leaves_the_native_scope_unmeasured(self):
        # The native figure is a separate scope: gcov runs over one C translation unit in
        # `.github/workflows/verify-native-core.yml` with no threshold, so a Python
        # bootstrap must not imply anything about it.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "coverage-floor.json"
            path.write_text(json.dumps({"schema": gate.FLOOR_SCHEMA, "status": "NOT MEASURED",
                                        "line_floor": None, "history": [],
                                        "measurement": {"native_gcov_percent": "NOT MEASURED",
                                                        "python_line_percent": "NOT MEASURED"}}),
                            encoding="utf-8")
            gate.ratchet(path, gate.load_floor(path), measurement(61.27), "bootstrap")
            written = json.loads(path.read_text("utf-8"))
        self.assertEqual(written["measurement"]["native_gcov_percent"], "NOT MEASURED")
        self.assertEqual(written["measurement"]["python_line_percent"], 61.27)

    def test_a_measurement_without_provenance_records_unknown_not_zero(self):
        # `measurement()` below omits the provenance fields on purpose: the record must
        # say `unknown` rather than invent a revision or a skip count.
        with tempfile.TemporaryDirectory() as tmp:
            floor = floor_file(Path(tmp))
            gate.ratchet(floor, gate.load_floor(floor), measurement(61.27), "bootstrap")
            entry = json.loads(floor.read_text("utf-8"))["history"][-1]
        self.assertEqual(entry["revision"], "unknown")
        self.assertEqual(entry["python_version"], "unknown")
        self.assertEqual(entry["skipped"], 0)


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


class AdmittedInvocationTests(unittest.TestCase):
    """The ratchet must stay wired into the environment that runs the tests.

    Every case above proves the gate's arithmetic. None of them proves that anything
    invokes it: the finding this module exists to close was a policy with no admitted
    measurement behind it, and a gate wired to nothing looks exactly like a gate that
    passes. These assertions read the workflow text, the same way
    `tests/test_offline_gate_selection_parity.py` pins the shared workflow's selection,
    so deleting the leg fails a test rather than quietly restoring the old state.
    """

    WORKFLOW = ROOT / ".github" / "workflows" / "verify-offline-review-gates.yml"
    CONSOLIDATED = ROOT / ".github" / "workflows" / "main-verification.yml"

    @classmethod
    def setUpClass(cls):
        cls.text = cls.WORKFLOW.read_text(encoding="utf-8")
        cls.job = cls.text.split("  verify-coverage-ratchet:", 1)
        assert len(cls.job) == 2, "the coverage ratchet leg is absent from the shared workflow"
        cls.body = cls.job[1].split("\n  verify-", 1)[0]

    def test_the_leg_runs_the_ratchet_in_check_mode(self):
        self.assertIn("engineering.tooling.quality.measure_coverage --check", self.body)
        self.assertIn("inputs.selection == 'verify-coverage-ratchet'", self.text)

    def test_the_leg_installs_the_pinned_lock_as_its_only_version_authority(self):
        # The version authority is the committed lock, never an unpinned index pull.
        self.assertIn("-r .github/dependencies/verification-requirements.txt", self.body)
        self.assertIn("--require-hashes", self.body)
        install = [line for line in self.body.splitlines() if "pip install" in line]
        self.assertTrue(install, "the leg installs no coverage tool at all")

    def test_the_leg_does_not_swallow_a_refusal(self):
        # `|| true` here would relocate the failure into silence, which is the exact
        # defect `verify-priority-batch.yml` documents for its own CAN step.
        self.assertNotIn("|| true", self.body)
        self.assertNotIn("continue-on-error", self.body)
        self.assertIn("exit 1", self.body)

    def test_the_leg_is_reachable_from_the_consolidated_run(self):
        self.assertIn("verify-offline-review-gates.yml",
                      self.CONSOLIDATED.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
