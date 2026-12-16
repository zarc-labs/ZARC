"""Native Renode observations must cite an artifact digested from the run (ZARC-REV-000002).

Every TSV and Robot report written below is host test scaffolding inside a temporary directory,
created to exercise the gate. Nothing here is retained evidence, and no case is claimed to have
executed on a target: Renode and the Zephyr SDK are not required by these tests.
"""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from engineering.simulation.native_ecu_renode import (_ORIGINS, _case_samples, observations,
                                                      validate_samples)
from engineering.simulation.native_ecu_scenario import default_scenario

GPIO_ROWS = "0\t0\t0\n1\t1\t1\n2\t0\t0\n"
DAC_ROWS = "0\t0\n1\t2048\n2\t4095\n"
ADC_ROWS = "0\t0\n1\t32768\n2\t65535\n"
CASES = ("gpio", "dac", "adc-voltage", "pwm-duty", "smoke", "watchdog")
# One guest IO capture in the exact form the pinned firmware prints, for the scenario binding.
CAPTURE = (b"ZARC-IO READY\n"
           b"ZARC-IO RESULT 0 0 0 0 0 20 UNUSED 500\n"
           b"ZARC-IO RESULT 1 1 32768 2048 5000 31 UNUSED 480\n"
           b"ZARC-IO RESULT 2 0 65535 4095 2500 41 UNAVAILABLE -22\n")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def stage(root, artifacts=()):
    """Write the named retained measurement files and a Robot report; return its identity."""
    folder = root / "build/matrix-evidence"
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in artifacts:
        (folder / name).write_text(text)
    report = root / "robot_output.xml"
    report.write_text("<robot><suite><test status='PASS'/></suite></robot>\n")
    return ("robot_output.xml", digest(report))


class AdcOriginTests(unittest.TestCase):
    """The adc-voltage case may only report counts its retained artifact carries."""

    def test_adc_values_are_read_from_the_observed_artifact(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root, (("adc-observed.tsv", ADC_ROWS),))
            record = _case_samples("adc-voltage", root, robot)["adc15"]
            self.assertEqual(record["samples"], [0, 32768, 65535])
            self.assertEqual(record["origin"], "GUEST_UART_ASSERTION")
            self.assertEqual(record["provenance"], {
                "basis": "OBSERVED_ROWS", "artifact": "build/matrix-evidence/adc-observed.tsv",
                "artifact_sha256": digest(root / "build/matrix-evidence/adc-observed.tsv")})

    def test_adc_without_artifact_is_refused(self):
        for artifacts in ((), (("adc-observed.tsv", "0\t0\n1\t32768\n2\t65535\n" * 2),),
                          (("adc-observed.tsv", "0\t0\n1\t32768\n2\t65000\n"),)):
            with self.subTest(artifacts=artifacts), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                robot = stage(root, artifacts)
                with self.assertRaises(ValueError):
                    _case_samples("adc-voltage", root, robot)

    def test_adc_record_rejects_hardcoded_counts_under_a_capture_origin(self):
        """The pre-remediation shape: fixed counts, capture label, no artifact read at all."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root, (("adc-observed.tsv", ADC_ROWS),))
            claimed = {"adc15": {"samples": [0, 32768, 65535], "origin": "GUEST_UART_ASSERTION"}}
            with self.assertRaises(ValueError):
                validate_samples(claimed, root, robot)
            for provenance in ({"basis": "OBSERVED_ROWS"},
                               {"basis": "OBSERVED_ROWS", "artifact": "build/matrix-evidence/x.tsv"},
                               {"basis": "OBSERVED_ROWS", "artifact": "build/elsewhere/a.tsv",
                                "artifact_sha256": "0" * 64},
                               {"basis": "OBSERVED_ROWS",
                                "artifact": "build/matrix-evidence/adc-observed.tsv",
                                "artifact_sha256": "0" * 64},
                               {"basis": "ROBOT_RESULT", "artifact": "robot_output.xml",
                                "samples_backed_by": None}):
                record = dict(claimed["adc15"], provenance=dict(provenance))
                with self.subTest(provenance=provenance), self.assertRaises(ValueError):
                    validate_samples({"adc15": record}, root, robot)

    def test_artifact_changed_after_digesting_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root, (("adc-observed.tsv", ADC_ROWS),))
            record = _case_samples("adc-voltage", root, robot)["adc15"]
            (root / "build/matrix-evidence/adc-observed.tsv").write_text("0\t0\n1\t1\n2\t2\n")
            with self.assertRaises(ValueError):
                validate_samples({"adc15": record}, root, robot)


class CaptureOriginInvariantTests(unittest.TestCase):
    """The gate is general: it applies to every declared origin, including future cases."""

    def test_robot_pass_never_backs_reported_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root)
            honest = {"wake": {"samples": None, "asserted_wake_sequence": [1, 2, 3],
                               "origin": "GUEST_UART_ASSERTION",
                               "provenance": {"basis": "ROBOT_RESULT", "artifact": robot[0]}}}
            self.assertEqual(validate_samples(honest, root, robot), honest)
            claimed = {"wake": dict(honest["wake"], samples=[1, 2, 3])}
            with self.assertRaises(ValueError):
                validate_samples(claimed, root, robot)

    def test_undeclared_origin_and_basis_are_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root, (("adc-observed.tsv", ADC_ROWS),))
            base = _case_samples("adc-voltage", root, robot)["adc15"]
            for origin in ("RENODE_GUEST_SCOPE_CAPTURE", "MODEL_ONLY", "", None):
                with self.subTest(origin=origin), self.assertRaises(ValueError):
                    validate_samples({"adc15": dict(base, origin=origin)}, root, robot)
            provenance = dict(base["provenance"], basis="ARTIFACT_OF_CONVENIENCE")
            with self.assertRaises(ValueError):
                validate_samples({"adc15": dict(base, provenance=provenance)}, root, robot)
            with self.assertRaises(ValueError):
                validate_samples({}, root, robot)

    def test_assertion_only_cases_require_the_digested_robot_report(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root)
            for case in ("pwm-duty", "smoke", "watchdog"):
                record = _case_samples(case, root, robot)
                self.assertIsNone(next(iter(record.values()))["samples"])
                self.assertEqual(next(iter(record.values()))["provenance"],
                                 {"basis": "ROBOT_RESULT", "artifact": "robot_output.xml"})
                with self.subTest(case=case), self.assertRaises(ValueError):
                    _case_samples(case, root)
            stale = ("robot_output.xml", "0" * 64)
            for case in ("pwm-duty", "smoke", "watchdog"):
                with self.subTest(case=case), self.assertRaises(ValueError):
                    validate_samples(_case_samples(case, root, robot), root, stale)

    def test_unknown_native_case_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root)
            for case in ("io-control", "can", "invented-case"):
                with self.subTest(case=case), self.assertRaises(ValueError):
                    _case_samples(case, root, robot)

    def test_scenario_ports_require_the_bound_uart_capture(self):
        report = observations(default_scenario(), CAPTURE)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root)
            with self.assertRaises(ValueError):
                validate_samples(report["ports"], root, robot)
            capture = root / "build/matrix-evidence/io-native.uart"
            capture.write_bytes(CAPTURE)
            provenance = {"basis": "GUEST_UART_CAPTURE",
                          "artifact": "build/matrix-evidence/io-native.uart",
                          "artifact_sha256": digest(capture)}
            records = {name: dict(record, provenance=dict(provenance))
                       for name, record in report["ports"].items()}
            self.assertEqual(validate_samples(records, root, robot), records)
            for name, record in records.items():
                bound = dict(record, provenance={**provenance, "artifact_sha256": "0" * 64})
                with self.subTest(port=name), self.assertRaises(ValueError):
                    validate_samples({name: bound}, root, robot)

    def test_declared_vocabulary_covers_every_origin_used_by_a_case(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root, (("gpio-observed.tsv", GPIO_ROWS), ("dac-observed.tsv", DAC_ROWS),
                                 ("adc-observed.tsv", ADC_ROWS)))
            for case in CASES:
                records = _case_samples(case, root, robot)
                validate_samples(records, root, robot)
                for name, record in records.items():
                    with self.subTest(case=case, port=name):
                        self.assertIn(record["origin"], _ORIGINS)
                        self.assertIn(record["provenance"]["basis"],
                                      _ORIGINS[record["origin"]])
                        if record["samples"] is not None:
                            self.assertNotEqual(record["provenance"]["basis"], "ROBOT_RESULT")
                            self.assertTrue(Path(root / record["provenance"]["artifact"]).is_file())


class UnchangedCaseTests(unittest.TestCase):
    """gpio and dac keep reporting the same values; only provenance binding was added."""

    def test_gpio_records(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root, (("gpio-observed.tsv", GPIO_ROWS),))
            records = _case_samples("gpio", root, robot)
            self.assertEqual(records["button"]["samples"], [0, 1, 0])
            self.assertEqual(records["led"]["samples"], [0, 1, 0])
            self.assertEqual(records["button"]["origin"], "RENODE_GPIO_UART")
            self.assertEqual(records["led"]["origin"], "RENODE_LED_ASSERTION")
            self.assertEqual({r["provenance"]["artifact"] for r in records.values()},
                             {"build/matrix-evidence/gpio-observed.tsv"})
            (root / "build/matrix-evidence/gpio-observed.tsv").write_text("0\t0\t0\n1\t1\t1\n2\t1\t1\n")
            with self.assertRaises(ValueError):
                _case_samples("gpio", root, robot)

    def test_dac_records(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            robot = stage(root, (("dac-observed.tsv", DAC_ROWS),))
            record = _case_samples("dac", root, robot)["dac1"]
            self.assertEqual(record["raw_codes"], [0, 2048, 4095])
            self.assertEqual(record["samples"], [0, 32776, 65535])
            self.assertEqual(record["resolution_bits"], 12)
            self.assertEqual(record["origin"], "RENODE_DAC_OUTPUT_REGISTER_ASSERTION")
            (root / "build/matrix-evidence/dac-observed.tsv").write_text("0\t0\n1\t2048\n2\t4000\n")
            with self.assertRaises(ValueError):
                _case_samples("dac", root, robot)


if __name__ == "__main__":
    unittest.main()
