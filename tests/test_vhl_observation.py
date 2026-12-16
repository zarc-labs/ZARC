"""Regression tests for evidence-bound P01 scenario observation."""
# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, relative, path=None):
    """Import a lab module by file, optionally with its own directory importable."""
    if path is not None and str(path) not in sys.path:
        sys.path.insert(0, str(path))
    try:
        spec = importlib.util.spec_from_file_location(name, ROOT / relative)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        if path is not None and sys.path and sys.path[0] == str(path):
            sys.path.pop(0)


VERIFICATION = ROOT / "simulation" / "virtual-lab" / "verification"
runner = load("p01_scenario_runner", "simulation/virtual-lab/scenarios/p01_scenario_runner.py")
gate = load("p01_gate", "simulation/virtual-lab/verification/p01_gate.py", VERIFICATION)
metrics = load("p01_metrics", "simulation/virtual-lab/verification/p01_metrics.py", VERIFICATION)
plant = load("p01_plant", "simulation/renode/p01_plant.py")
feedback = load("p01_feedback", "simulation/renode/p01_feedback.py")
lab = load("zarc_renode_lab", "simulation/renode/lab.py")


def scenario_file(root, steps, requirements=("ZARC-SVC-003",), status="DEFINED"):
    path = root / "case.json"
    path.write_text(json.dumps({"id": "SCN-FUNC-900", "name": "case", "status": status,
                                "requirements": list(requirements), "steps": steps}),
                    encoding="utf-8", newline="\n")
    return path


def evaluate(evidence, steps, requirements=("ZARC-SVC-003",), status="DEFINED"):
    """Run one scenario against a real evidence tree with a discovered file list."""
    with tempfile.TemporaryDirectory() as directory:
        scenario = scenario_file(Path(directory), steps, requirements, status)
        return runner.run(scenario, runner.discover(evidence), evidence,
                          runner.controlled_ids(), "0" * 40)


class ObservationTests(unittest.TestCase):
    def evaluate(self, evidence, steps, requirements=("ZARC-SVC-003",), status="DEFINED"):
        return evaluate(evidence, steps, requirements, status)

    def test_unbound_step_is_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.evaluate(Path(directory), [{"action": "boot", "expected": "ready"}])
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertEqual(result["steps_bound"], 0)
            self.assertEqual(result["steps"][0]["reason"], "UNBOUND_STEP")

    def test_missing_artifact_is_not_run_not_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.evaluate(Path(directory), [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "uart_marker", "artifact": "absent/*.uart",
                                "pattern": "ZARC-P01-NET front READY runtime=1"}}])
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertIn("no retained artifact", result["steps"][0]["reason"])

    def test_present_capture_without_marker_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            capture = evidence / "p01-plant-evidence" / "embedded"
            capture.mkdir(parents=True)
            (capture / "front.uart").write_text("ZARC-P01-NET front FAIL init\n", encoding="utf-8")
            result = self.evaluate(evidence, [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "uart_marker",
                                "artifact": "p01-plant-evidence/embedded/*.uart",
                                "pattern": "ZARC-P01-NET (front|rear) READY runtime=1"}}])
            self.assertEqual(result["observation_verdict"], "FAIL")

    def test_matching_marker_records_artifact_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            capture = evidence / "p01-plant-evidence" / "embedded"
            capture.mkdir(parents=True)
            (capture / "front.uart").write_text("ZARC-P01-NET front READY runtime=1\n",
                                                encoding="utf-8")
            result = self.evaluate(evidence, [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "uart_marker",
                                "artifact": "p01-plant-evidence/embedded/*.uart",
                                "pattern": "ZARC-P01-NET (front|rear) READY runtime=1"}}])
            self.assertEqual(result["observation_verdict"], "PASS")
            self.assertEqual(result["steps_bound"], 1)
            evidence_record = result["steps"][0]["evidence"]
            self.assertEqual(len(evidence_record["observations"][0]["sha256"]), 64)
            self.assertEqual(evidence_record["observations"][0]["artifact"],
                             "p01-plant-evidence/embedded/front.uart")

    def test_partially_bound_scenario_cannot_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            results = evidence / "p01-results"
            results.mkdir(parents=True)
            (results / "robot_output.xml").write_text(
                '<robot><test name="Example"><status status="PASS"/></test></robot>',
                encoding="utf-8")
            result = self.evaluate(evidence, [
                {"action": "boot", "expected": "ready",
                 "observation": {"kind": "robot_test", "artifact": "p01-results/*",
                                 "test": "Example"}},
                {"action": "wait", "expected": "settled"}])
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertEqual(result["steps_bound"], 1)

    def test_failed_robot_test_is_a_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            results = evidence / "p01-results"
            results.mkdir(parents=True)
            (results / "robot_output.xml").write_text(
                '<robot><test name="Example"><status status="FAIL"/></test></robot>',
                encoding="utf-8")
            result = self.evaluate(evidence, [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "robot_test", "artifact": "p01-results/*",
                                "test": "Example"}}])
            self.assertEqual(result["observation_verdict"], "FAIL")

    def test_unrecorded_robot_test_is_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            results = evidence / "p01-results"
            results.mkdir(parents=True)
            (results / "robot_output.xml").write_text(
                '<robot><test name="Other"><status status="PASS"/></test></robot>',
                encoding="utf-8")
            result = self.evaluate(evidence, [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "robot_test", "artifact": "p01-results/*",
                                "test": "Example"}}])
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertEqual(result["steps_bound"], 0)

    def test_unknown_binding_kind_is_an_error(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.evaluate(Path(directory), [{
                "action": "boot", "expected": "ready",
                "observation": {"kind": "promise", "artifact": "x"}}])
            self.assertEqual(result["observation_verdict"], "FAIL")
            self.assertEqual(result["steps"][0]["verdict"], "ERROR")

    def test_identifier_outside_register_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                self.evaluate(Path(directory), [{"action": "a", "expected": "b"}],
                              ("ZARC-FAKE-999",))

    def test_declared_pass_never_changes_the_recorded_verdict(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.evaluate(Path(directory), [{"action": "a", "expected": "b"}],
                                   status="PASS")
            self.assertEqual(result["declared_status"], "PASS")
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertEqual(result["acceptance"], "NOT RUN")

    def test_shipped_scenarios_are_not_self_certifying(self):
        scenarios = ROOT / "simulation/virtual-lab/scenarios"
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            # The discovered inventory is passed rather than an empty list, so every
            # binding artifact is resolved through the same path guard a real evidence
            # tree uses, and a malformed binding is caught here instead of being skipped.
            files = runner.discover(evidence)
            known = runner.controlled_ids()
            bindings = 0
            for path in sorted(scenarios.glob("p01-*.json")):
                for step in json.loads(path.read_text(encoding="utf-8")).get("steps", []):
                    binding = step.get("observation")
                    if binding is None:
                        continue
                    bindings += 1
                    try:
                        runner.matching(files, evidence, binding["artifact"])
                    except ValueError as error:
                        self.fail(f"{path.name}: {error}")
                result = runner.run(path, files, evidence, known, "0" * 40)
                self.assertEqual(result["observation_verdict"], "NOT_RUN", path.name)
                self.assertEqual(result["steps_bound"], 0, path.name)
                self.assertNotEqual(result["declared_status"], "PASS", path.name)
            self.assertGreater(bindings, 0, "the shipped scenarios declare no binding")

    # The embedded plant captures hold the Zephyr application lines and the HPC logs hold the
    # Linux application lines. ZARC-P01-LIFE is matched by Renode UART testers inside
    # simulation/renode/p01-network.robot but is never written to a retained capture, so binding
    # it as a marker can only ever report a contradiction of behaviour the native run did observe.
    MARKER_CARRIERS = {
        "ZARC-P01-NET": ("p01-plant-evidence/",),
        "ZARC-P01-PLANT": ("p01-plant-evidence/",),
        "ZARC-P01-DIAG": ("p01-plant-evidence/",),
        "ZARC-P01-METRIC": ("p01-plant-evidence/",),
        "ZARC-P01-HPC": ("p01-hpc-evidence/",),
        "ZARC-P01-GRANT": ("p01-hpc-evidence/",),
        "ZARC-P01-JOURNAL": ("p01-hpc-evidence/",),
        "ZARC-P01-LIFE": (),
    }

    def test_shipped_marker_bindings_name_a_carrier(self):
        scenarios = ROOT / "simulation/virtual-lab/scenarios"
        for path in sorted(scenarios.glob("p01-*.json")):
            for step in json.loads(path.read_text(encoding="utf-8")).get("steps", []):
                binding = step.get("observation")
                if not binding or binding["kind"] != "uart_marker":
                    continue
                marker = binding["pattern"].split()[0]
                self.assertIn(marker, self.MARKER_CARRIERS, f"{path.name}: {marker}")
                self.assertTrue(any(binding["artifact"].startswith(carrier)
                                    for carrier in self.MARKER_CARRIERS[marker]),
                                f"{path.name}: {marker} is not retained under {binding['artifact']}")

    def test_untraced_evidence_tree_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            origin, stamps = runner.provenance(runner.discover(evidence), evidence, "0" * 40)
            self.assertEqual(origin, "UNTRACED")
            self.assertEqual(stamps, [])

    def test_binding_paths_escape_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory).resolve()
            files = runner.discover(evidence)
            for pattern in ("/etc/passwd", "../*", "C:/Windows/*"):
                with self.assertRaises(ValueError):
                    runner.matching(files, evidence, pattern)


class EvidenceOracleTests(unittest.TestCase):
    """The observation layer must treat a contradiction as a contradiction."""

    METRIC_LINE = ("ZARC-P01-METRIC {role} generation=1 elapsed_ms=2 pending=0 peak=1 "
                   "capacity=4 stack_free=500 refused=0 expired=0 dropped=0\n")

    def report(self, directory, body):
        path = Path(directory) / "robot_output.xml"
        path.write_text(body, encoding="utf-8", newline="\n")
        return path

    def write_metrics(self, root, overrides=None):
        for role in metrics.ROLES:
            (root / (role + ".uart")).write_text((overrides or {}).get(
                role, self.METRIC_LINE.format(role=role)), encoding="utf-8", newline="\n")

    def test_suite_level_status_must_pass(self):
        passing = '<test name="Example"><status status="PASS"/></test>'
        with tempfile.TemporaryDirectory() as directory:
            folder = self.report(directory, f"<robot><suite>{passing}</suite></robot>").parent
            with self.assertRaises(ValueError):
                gate.verify_robot(folder, {"Example"})
            self.report(folder, f"<robot><suite>{passing}<status status=\"FAIL\"/></suite></robot>")
            with self.assertRaises(ValueError):
                gate.verify_robot(folder, {"Example"})
            not_run = f'<robot><suite>{passing}<status status="NOT RUN"/></suite></robot>'
            self.report(folder, not_run)
            with self.assertRaises(ValueError):
                gate.verify_robot(folder, {"Example"})
            self.report(folder, f"<robot><suite>{passing}<status status=\"PASS\"/></suite></robot>")
            self.assertEqual(gate.verify_robot(folder, {"Example"}), ["Example"])

    def test_hyphenated_and_line_end_failure_markers_reject_capture(self):
        good = "ZARC-P01-PLANT front adc=0 demand=1 output=0 seq=1\n"
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "front.uart"
            session = plant.P01Plant()
            session.start_plant(capture.with_name("grants.jsonl"))
            capture.write_text(good, encoding="utf-8", newline="\n")
            self.assertEqual(session.observe_sample("front", capture, "1", "0")["seq"], 1)
            for marker in ("ZARC-P01-DIAG front STORAGE-FAIL\n",
                           "ZARC-P01-DIAG front STORAGE-CLOSE-FAIL\n",
                           "ZARC-P01-NET front FAIL\n"):
                with self.subTest(marker=marker):
                    capture.write_text(good + marker, encoding="utf-8", newline="\n")
                    with self.assertRaises(ValueError):
                        session.observe_sample("front", capture, "1", "0")
                    capture.write_text(marker, encoding="utf-8", newline="\n")
                    with self.assertRaises(ValueError):
                        session.observe_sample("front", capture, "1", "0")

    def test_every_retained_plant_row_must_advance_the_sequence(self):
        line = "ZARC-P01-PLANT front adc=0 demand=1 output=0 seq=%d\n"
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "front.uart"
            session = plant.P01Plant()
            session.start_plant(capture.with_name("grants.jsonl"))
            capture.write_text("".join(line % n for n in (1, 2, 3)),
                               encoding="utf-8", newline="\n")
            self.assertEqual(session.observe_sample("front", capture, "1", "0")["seq"], 3)
            for broken in ((1, 2, 2), (3, 1), (2, 1)):
                with self.subTest(rows=broken):
                    capture.write_text("".join(line % n for n in broken),
                                       encoding="utf-8", newline="\n")
                    with self.assertRaises(ValueError):
                        session.observe_sample("front", capture, "1", "0")

    def test_every_retained_feedback_row_must_advance_the_sequence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            feedback.start_feedback("supply", str(root / "feedback.jsonl"))
            adc = round(feedback.feedback_voltage() * 65535 / 3300000)
            line = "ZARC-P01-PLANT front adc=%d demand=1 output=1 seq=%%d\n" % adc
            capture = root / "front.uart"
            capture.write_text(line % 1, encoding="utf-8", newline="\n")
            feedback.commit_feedback(capture, 1)
            for broken in ((2, 1), (1, 1)):
                with self.subTest(rows=broken):
                    capture.write_text("".join(line % n for n in broken),
                                       encoding="utf-8", newline="\n")
                    with self.assertRaises(ValueError):
                        feedback.commit_feedback(capture, 1)
            for marker_only in ("ZARC-P01-DIAG front STORAGE-FAIL\n",
                                "ZARC-P01-DIAG front STORAGE-CLOSE-FAIL\n"):
                with self.subTest(marker=marker_only):
                    capture.write_text(marker_only, encoding="utf-8", newline="\n")
                    with self.assertRaises(ValueError):
                        feedback.commit_feedback(capture, 1)
            capture.write_text(line % 2 + "ZARC-P01-DIAG front STORAGE-FAIL\n",
                               encoding="utf-8", newline="\n")
            with self.assertRaises(ValueError):
                feedback.commit_feedback(capture, 1)

    def test_metric_capture_with_failure_marker_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_metrics(root)
            self.assertEqual(len(metrics.verify(root)), len(metrics.ROLES))
            self.write_metrics(root, {"front": self.METRIC_LINE.format(role="front") +
                                      "ZARC-P01-DIAG front STORAGE-FAIL\n"})
            with self.assertRaises(ValueError):
                metrics.verify(root)

    def test_metric_like_line_is_not_silently_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_metrics(root)
            self.write_metrics(root, {"front": "ZARC-P01-METRICX front budget=none\n" +
                                       self.METRIC_LINE.format(role="front")})
            with self.assertRaises(ValueError):
                metrics.verify(root)

    def test_robot_report_declaring_a_dtd_is_refused(self):
        clean = ('<robot><suite><test name="A"><status status="PASS"/></test>'
                 '<status status="PASS"/></suite></robot>')
        with tempfile.TemporaryDirectory() as directory:
            report = self.report(directory, clean)
            self.assertEqual(lab.robot_result(report, ["A"]), 1)
            for declaration in ('<!DOCTYPE robot [<!ENTITY x "y">]>',
                                '<!doctype robot [<!entity x "y"]>',
                                '<!ENTITY x "y">'):
                with self.subTest(declaration=declaration):
                    self.report(directory, f"{declaration}{clean}")
                    with self.assertRaises(ValueError):
                        lab.robot_result(report, ["A"])

    def test_lockstep_robot_asserts_whole_marker_lines(self):
        suite = (ROOT / "simulation" / "providers" / "lockstep" / "lockstep.robot")
        lines = [line.strip() for line in suite.read_text(encoding="utf-8").splitlines()]
        self.assertIn("Library    String", lines)
        self.assertIn("${grant_text}=    Get File    ${OUT}/grants.txt", lines)
        self.assertIn("${uart_text}=    Get File    ${OUT}/native.uart", lines)
        self.assertIn("${grant_lines}=    Split To Lines    ${grant_text}", lines)
        self.assertIn("${uart_lines}=    Split To Lines    ${uart_text}", lines)
        self.assertFalse(any("Get File Lines" in line for line in lines))
        self.assertNotIn("${grant_lines}=    Get File    ${OUT}/grants.txt", lines)
        self.assertNotIn("${uart_lines}=    Get File    ${OUT}/native.uart", lines)
        # A marker must be counted as a whole line exactly once. List membership
        # would accept the same marker retained twice, and a blob match would
        # accept one quoted inside another message.
        # Robot's third argument is a start index, not an expected count.
        # Require the returned count to be asserted immediately for both lists.
        for count_line in (
            "${count}=    Count Values In List    ${grant_lines}    ZARC-LOCKSTEP CLOCK PASS",
            "${count}=    Count Values In List    ${uart_lines}    ${marker}",
        ):
            self.assertEqual(lines.count(count_line), 1)
            index = lines.index(count_line)
            self.assertEqual(lines[index + 1], "Should Be Equal As Integers    ${count}    1")
        text = "\n".join(lines)
        for marker in ("ZARC-SIL BOOT",
                       "ZARC-SIL CODEC ROUNDTRIP OK",
                       "ZARC-SIL TRUNCATED REJECTED",
                       "ZARC-SIL WAKE 3",
                       "ZARC-SIL SMOKE DONE"):
            self.assertIn(marker, text)
        # Either retained record carrying a standalone failure token contradicts
        # the run, which is what the Python capture oracles already require.
        self.assertIn("Should Not Match Regexp    ${line}    ${FAIL_TOKEN}", lines)

    def test_robot_report_with_a_failure_message_is_refused(self):
        base = ('<robot><suite><test name="A"><status status="PASS"/></test>'
                '<status status="PASS"/></suite>')
        with tempfile.TemporaryDirectory() as directory:
            # A warning is not a contradiction of the recorded statuses.
            report = self.report(directory, base
                                 + '<errors><msg level="WARN">slow</msg></errors></robot>')
            self.assertEqual(lab.robot_result(report, ["A"]), 1)
        for fragment in ('<errors><msg level="FAIL">teardown</msg></errors>',
                         '<errors><msg level="ERROR">teardown</msg></errors>',
                         '<kw><msg level="FAIL">inside a passing test</msg></kw>'):
            # A failure outside a test body reaches only <errors>, so no recorded
            # status contradicts it, and a keyword can log a failure under a
            # parent status that was written as passing.
            with self.subTest(message=fragment), tempfile.TemporaryDirectory() as directory:
                report = self.report(directory, base + fragment + '</robot>')
                with self.assertRaises(ValueError):
                    lab.robot_result(report, ["A"])

    def robot_step(self, name):
        return {"action": "run", "expected": "recorded",
                "observation": {"kind": "robot_test", "artifact": "p01-results/*", "test": name}}

    def test_skipped_robot_test_is_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            results = evidence / "p01-results"
            results.mkdir(parents=True)
            (results / "robot_output.xml").write_text(
                '<robot><test name="Example"><status status="SKIP"/></test></robot>',
                encoding="utf-8", newline="\n")
            result = evaluate(evidence, [self.robot_step("Example")])
            self.assertEqual(result["observation_verdict"], "NOT_RUN")
            self.assertEqual(result["steps_bound"], 0)
            self.assertIn("skipped", result["steps"][0]["reason"])

    def test_skipped_sibling_does_not_hide_a_failure_or_a_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            results = evidence / "p01-results"
            results.mkdir(parents=True)
            (results / "robot_output.xml").write_text(
                '<robot><test name="Other"><status status="SKIP"/></test>'
                '<test name="Example"><status status="FAIL"/></test></robot>',
                encoding="utf-8", newline="\n")
            self.assertEqual(evaluate(evidence, [self.robot_step("Example")])
                             ["observation_verdict"], "FAIL")
            (results / "robot_output.xml").write_text(
                '<robot><test name="Other"><status status="SKIP"/></test>'
                '<test name="Example"><status status="PASS"/></test></robot>',
                encoding="utf-8", newline="\n")
            result = evaluate(evidence, [self.robot_step("Example")])
            self.assertEqual(result["observation_verdict"], "PASS")
            self.assertEqual(result["steps"][0]["evidence"]["skipped_tests"], 1)


if __name__ == "__main__":
    unittest.main()
