# SPDX-License-Identifier: Apache-2.0
"""Hold the prerequisite self-check to honest answers [Z3-009].

The README quickstart states a full Git checkout of the history, Python 3.10+, OpenSSH and
Poppler, and the gates shell out to `git`, `ssh-keygen` and `pdftotext`. `zarc doctor` is the
product command that probes them. These tests do not assert what the developer's host happens
to carry -- they assert the properties that make the report worth reading: every gap names a
remediation, every check cites the record that advertises the prerequisite and the code that
depends on it, a probe that could not be made is never reported as satisfied, and a shallow
clone or a non-Poppler front-end is refused by name.
"""
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from engineering.tooling.quality import prerequisite_doctor as doctor

ROOT = Path(__file__).resolve().parents[1]


class ReportShapeTests(unittest.TestCase):
    def test_report_names_the_real_host(self):
        report = doctor.build_report()
        self.assertEqual(report["schema"], doctor.SCHEMA)
        self.assertIn(report["verdict"], ("PASS", "FAIL"))
        self.assertEqual({c["name"] for c in report["checks"]},
                         {"python", "git", "openssh", "pdftotext", "node", "checkout"})
        self.assertEqual(report["gaps"],
                         [c["name"] for c in report["checks"] if c["status"] != doctor.SATISFIED])
        self.assertEqual(report["verdict"], "PASS" if not report["gaps"] else "FAIL")

    def test_every_check_cites_a_real_advertisement_and_dependent(self):
        for check in doctor.build_report()["checks"]:
            for field in ("advertised_by", "required_by"):
                self.assertTrue(check[field], f"{check['name']} cites nothing in {field}")
                source = check[field].split(" ")[0]
                # A citation is a path plus prose; the path has to resolve somewhere in the tree.
                bases = (ROOT, ROOT / "src", ROOT / "src" / "engineering")
                self.assertTrue(any((base / source).is_file() for base in bases),
                                f"{check['name']} cites {check[field]!r}, which resolves to no "
                                "file in this repository")

    def test_a_gap_always_names_what_to_do(self):
        for check in doctor.build_report()["checks"]:
            if check["status"] != doctor.SATISFIED:
                self.assertTrue(check["remediation"],
                                f"{check['name']} is {check['status']} with no remediation")

    def test_json_form_is_the_same_document(self):
        with patch("builtins.print") as printed:
            doctor.main(["--json"])
        document = json.loads(printed.call_args[0][0])
        self.assertEqual(document["schema"], doctor.SCHEMA)
        self.assertEqual([c["name"] for c in document["checks"]],
                         [c["name"] for c in doctor.build_report()["checks"]])


class ProbeTests(unittest.TestCase):
    def test_missing_program_is_unsatisfied_and_names_the_program(self):
        with patch.object(doctor.shutil, "which", return_value=None):
            result = doctor.check_git()
        self.assertEqual(result["status"], doctor.UNSATISFIED)
        self.assertIn("Git", result["remediation"])

    def test_shallow_clone_is_refused_by_name(self):
        answers = {"git rev-parse --is-shallow-repository": "true",
                   "git rev-list --count HEAD": "1",
                   "git --version": "git version 2.56.0"}
        with patch.object(doctor.shutil, "which", return_value="/usr/bin/git"), \
                patch.object(doctor, "output_bounded",
                             side_effect=lambda command, **kw: answers[" ".join(command)] + "\n"):
            result = doctor.check_git()
        self.assertEqual(result["status"], doctor.UNSATISFIED)
        self.assertEqual(result["value"]["shallow"], "true")
        self.assertIn("git fetch --unshallow", result["remediation"])

    def test_full_history_is_satisfied(self):
        answers = {"git rev-parse --is-shallow-repository": "false",
                   "git rev-list --count HEAD": "5834", "git --version": "git version 2.56.0\n"}
        with patch.object(doctor.shutil, "which", return_value="/usr/bin/git"), \
                patch.object(doctor, "output_bounded",
                             side_effect=lambda command, **kw: answers[" ".join(command)] + "\n"):
            result = doctor.check_git()
        self.assertEqual(result["status"], doctor.SATISFIED)
        self.assertEqual(result["value"]["revisions"], 5834)
        self.assertIsNone(result["remediation"])

    def test_a_hung_probe_is_unknown_never_satisfied(self):
        with patch.object(doctor.shutil, "which", return_value="/usr/bin/git"), \
                patch.object(doctor, "output_bounded",
                             side_effect=subprocess.TimeoutExpired(cmd="git", timeout=1)):
            result = doctor.check_git()
        self.assertEqual(result["status"], doctor.UNKNOWN)
        self.assertIn("TimeoutExpired", result["value"]["error"])
        self.assertTrue(result["remediation"])

    def test_xpdf_front_end_is_refused_by_name(self):
        banner = "pdftotext version 4.06 [www.xpdfreader.com]"
        with patch.object(doctor, "pdftotext_frontend", return_value={
                "front_end": "xpdf", "version": "4.06", "banner": banner,
                "validated_version": "24.02.0-1ubuntu9.11", "probe": "OK"}):
            result = doctor.check_pdftotext()
        self.assertEqual(result["status"], doctor.UNSATISFIED)
        self.assertIn("xpdf", result["remediation"])
        self.assertIn("verification-poppler-lock.txt", result["remediation"])

    def test_poppler_front_end_is_satisfied(self):
        with patch.object(doctor, "pdftotext_frontend", return_value={
                "front_end": "poppler", "version": "24.02.0", "banner": "pdftotext version 24.02.0",
                "validated_version": "24.02.0-1ubuntu9.11", "probe": "OK"}):
            result = doctor.check_pdftotext()
        self.assertEqual(result["status"], doctor.SATISFIED)
        self.assertIsNone(result["remediation"])

    def test_python_below_the_declared_floor_is_refused(self):
        with patch.object(doctor.sys, "version_info", (3, 9, 19, "final", 0)):
            result = doctor.check_python()
        self.assertEqual(result["status"], doctor.UNSATISFIED)
        self.assertIn("requires-python", result["remediation"])

    def test_installed_python_floor_reads_distribution_metadata(self):
        with patch.object(cli, "_resolve_root", return_value=("installed", ROOT)), \
                patch.object(doctor.metadata, "metadata", return_value={"Requires-Python": ">=3.10"}):
            result = doctor.check_python()
        self.assertEqual(result["status"], doctor.SATISFIED)
        self.assertEqual(result["value"]["declared"], ">=3.10")
        self.assertIn("distribution metadata", result["required_by"])

    def test_node_probe_reports_the_version_it_found(self):
        with patch.object(doctor.shutil, "which", return_value="/usr/bin/node"), \
                patch.object(doctor, "output_bounded", return_value="v22.1.0\n"):
            result = doctor.check_node()
        self.assertEqual((result["status"], result["value"]["version"]),
                         (doctor.SATISFIED, "v22.1.0"))


class DispatchTests(unittest.TestCase):
    def test_doctor_is_a_registered_command_and_a_top_level_verb(self):
        from engineering.tooling.catalog import TOOLS

        self.assertIn("prerequisite_doctor", TOOLS)
        self.assertTrue(TOOLS["prerequisite_doctor"].executable)
        module = (ROOT / "src" / Path(*TOOLS["prerequisite_doctor"].module.split("."))).with_suffix(".py")
        self.assertTrue(module.is_file(), module)
        source = module.read_text(encoding="utf-8")
        self.assertIn('if __name__ == "__main__":', source)

    def test_a_gap_is_a_non_zero_exit_on_every_form(self):
        failing = {"schema": doctor.SCHEMA, "verdict": "FAIL", "gaps": ["pdftotext"],
                   "checks": []}
        with patch.object(doctor, "build_report", return_value=failing), \
                patch("builtins.print"):
            self.assertEqual(doctor.main([]), 1)
            self.assertEqual(doctor.main(["--json"]), 1)
            self.assertEqual(doctor.main(["--json", "--check"]), 1)

    def test_a_clean_host_exits_zero_in_every_form(self):
        passing = {"schema": doctor.SCHEMA, "verdict": "PASS", "gaps": [], "checks": []}
        with patch.object(doctor, "build_report", return_value=passing), \
                patch("builtins.print"):
            self.assertEqual(doctor.main([]), 0)
            self.assertEqual(doctor.main(["--json", "--check"]), 0)

    def test_cli_routes_the_verb_without_spawning_a_domain(self):
        from engineering import cli

        with patch.object(cli, "_execute", return_value=0) as execute:
            self.assertEqual(cli.main(["doctor", "--json"]), 0)
        self.assertEqual(execute.call_args[0][0],
                         ["-m", "engineering.tooling.quality.prerequisite_doctor"])
        self.assertEqual(execute.call_args[0][1], ["--json"])

    def test_cli_doctor_help_line_is_advertised(self):
        from engineering import cli

        with patch("builtins.print") as printed:
            cli._help()
        self.assertIn("       python -m engineering doctor [--json] [--check]",
                      [call[0][0] for call in printed.call_args_list])


if __name__ == "__main__":
    unittest.main()
