# SPDX-License-Identifier: Apache-2.0
"""Prove the GENESIS command surface is real: registered, importable, dispatchable.

The campaign forbids a capability that exists only as a register row. Each command
here must resolve through the catalog, import under its registered module name, be
listed and dispatched by the unified CLI, and produce output whose status tokens
are the underlying module's own. Success paths are exercised with synthetic
in-memory fixtures (retained capture bytes and scenario checkpoints); the heavier
verifier-environment commands are exercised through their own refusal paths, which
the underlying modules serialize as structured refusals or named refusal lines --
never through a stand-in that fakes availability. No assertion in this file reads a
mock: every subprocess is the real dispatcher.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from engineering.simulation import genesis_capture as gc  # noqa: E402
from engineering.tooling.catalog import TOOLS  # noqa: E402

# command name -> (domain, wrapper module, underlying module that owns the output)
COMMANDS = {
    "genesis_capture": ("simulation", "engineering.tooling.simulation.genesis_capture",
                        "engineering.simulation.genesis_capture", "--capture"),
    "genesis_scenario": ("simulation", "engineering.tooling.simulation.genesis_scenario",
                         "engineering.simulation.genesis_scenario", "--scenario"),
    "genesis_deployment": ("simulation", "engineering.tooling.simulation.genesis_deployment",
                           "engineering.simulation.genesis_deployment", "--source"),
    "genesis_diagnostics": ("simulation", "engineering.tooling.simulation.genesis_diagnostics",
                            "engineering.simulation.genesis_diagnostics", "--association"),
    "genesis_virtual_replacement": ("simulation",
                                    "engineering.tooling.simulation.genesis_virtual_replacement",
                                    "engineering.simulation.genesis_virtual_replacement",
                                    "--baseline-source"),
    "oaif6_can_binding": ("oaif", "engineering.tooling.verification.oaif6_can_binding",
                          "engineering.simulation.oaif6_can_binding", "--bundle"),
    "oaif6_data_projection": ("oaif", "engineering.tooling.verification.oaif6_data_projection",
                              "engineering.integration.oaif.edition6_data_projection",
                              "--bundle"),
    "oaif6_candidate": ("oaif", "engineering.tooling.verification.oaif6_candidate",
                        "engineering.integration.oaif.edition6_candidate", "bundle"),
}


def dispatch(args, timeout=180):
    """Run the real unified dispatcher from the checkout root."""
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.run([sys.executable, "-B", "-m", "engineering", *args],
                          cwd=str(ROOT), env=environment, capture_output=True,
                          text=True, timeout=timeout, check=False)


def capture_bytes():
    """One synthetic complete round: five zone samples, five acknowledgements."""
    lines = [gc.READY]
    lines += [gc.PREFIX + f"SAMPLE seq=1 zone={zone} value=0" for zone in range(1, 6)]
    lines += [gc.PREFIX + f"ACK seq=1 zone={zone} led=0" for zone in range(1, 6)]
    lines.append(gc.PREFIX + "ROUND seq=1 complete=1 warning=0")
    return ("\n".join(lines) + "\n").encode("ascii")


class GenesisCommandRegistrationTests(unittest.TestCase):
    def test_every_command_is_registered_executable_and_domain_correct(self):
        for name, (domain, module, _underlying, _flag) in sorted(COMMANDS.items()):
            with self.subTest(command=name):
                self.assertIn(name, TOOLS, f"{name} is not a catalog command name")
                tool = TOOLS[name]
                self.assertEqual(tool.domain, domain, f"{name} catalog domain moved")
                self.assertEqual(tool.module, module, f"{name} catalog module moved")
                self.assertTrue(tool.executable,
                                f"{name} must dispatch; executable=False leaves it a "
                                "register row with no command surface")

    def test_registered_wrapper_modules_import_under_their_registered_names(self):
        import importlib
        for name, (_domain, module, _underlying, _flag) in sorted(COMMANDS.items()):
            with self.subTest(command=name):
                self.assertEqual(importlib.import_module(module).__name__, module)

    def test_dispatcher_lists_every_command_in_its_domain(self):
        for name, (domain, _module, _underlying, _flag) in sorted(COMMANDS.items()):
            with self.subTest(command=name):
                completed = dispatch([domain])
                self.assertEqual(completed.returncode, 0, completed.stderr[-400:])
                self.assertIn(name.replace("_", "-"), completed.stdout,
                              f"dispatcher help for {domain} never lists {name}")


class GenesisCommandExecutionTests(unittest.TestCase):
    """Each command must reach the underlying module's own parser and output."""

    def test_help_is_answered_by_the_underlying_parser(self):
        for name, (domain, _module, _underlying, flag) in sorted(COMMANDS.items()):
            with self.subTest(command=name):
                completed = dispatch([domain, name.replace("_", "-"), "--help"])
                self.assertEqual(completed.returncode, 0, completed.stderr[-400:])
                self.assertIn(flag, completed.stdout,
                              f"{name}: --help did not reach the underlying option "
                              f"parser ({flag} missing); the dispatcher answered with "
                              "fallback prose instead of the module's usage")

    def test_genesis_capture_reports_retained_rounds_with_verbatim_status_tokens(self):
        raw = capture_bytes()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.log"
            path.write_bytes(raw)
            completed = dispatch("simulation genesis-capture --capture "
                                 f"{path.as_posix()} --sha256 {hashlib.sha256(raw).hexdigest()}"
                                 .split())
        self.assertEqual(completed.returncode, 0, completed.stderr[-400:])
        report = json.loads(completed.stdout)
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["producer_authenticity"], "NOT_ESTABLISHED")
        self.assertEqual(report["completed_rounds"], 1)

    def test_genesis_scenario_disposes_checkpoint_checks_from_retained_report(self):
        raw = capture_bytes()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            capture_path = root / "capture.log"
            capture_path.write_bytes(raw)
            capture_sha = hashlib.sha256(raw).hexdigest()
            inspected = dispatch(["simulation", "genesis-capture", "--capture",
                                  capture_path.as_posix(), "--sha256", capture_sha])
            self.assertEqual(inspected.returncode, 0, inspected.stderr[-400:])
            report = inspected.stdout.strip().encode("utf-8")
            report_path = root / "report.json"
            report_path.write_bytes(report)
            scenario = {"schema": "zarc.genesis-scenario/1", "id": "GEN-WIRE-SURFACE",
                        "checks": [{"sequence": 1, "zone": "front-left", "field": "button",
                                    "expected": 0},
                                   {"sequence": 1, "zone": "cabin", "field": "quality",
                                    "expected": "valid"}]}
            scenario_bytes = json.dumps(scenario, sort_keys=True).encode("utf-8")
            scenario_path = root / "scenario.json"
            scenario_path.write_bytes(scenario_bytes)
            completed = dispatch(["simulation", "genesis-scenario",
                                  "--scenario", scenario_path.as_posix(),
                                  "--scenario-sha256", hashlib.sha256(scenario_bytes).hexdigest(),
                                  "--report", report_path.as_posix(),
                                  "--report-sha256", hashlib.sha256(report).hexdigest(),
                                  "--capture-sha256", capture_sha])
        self.assertEqual(completed.returncode, 0, completed.stderr[-400:])
        verdict = json.loads(completed.stdout)
        self.assertEqual(verdict["verdict"], "MATCH")
        self.assertEqual(verdict["acceptance"], "NOT RUN")

    def test_verifier_environment_commands_refuse_structurally_without_them(self):
        """Absent pinned inputs must produce the underlying modules' own refusals.

        These four paths cannot report availability without a caller-provisioned
        verifier environment or pinned deployment inputs; the modules say so, and the
        command surface must relay that verdict verbatim rather than dress it up.
        """
        sha = hashlib.sha256(b"genesis-command-surface-probe").hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            missing = root / "absent.json"
            output = root / "vr-output"
            probes = {
                "genesis_deployment": [
                    "simulation", "genesis-deployment", "--source", str(missing),
                    "--commit", "0" * 40, "--project", str(missing),
                    "--project-sha256", sha, "--topology", str(missing),
                    "--topology-sha256", sha, "--catalog", str(missing),
                    "--catalog-sha256", sha],
                "genesis_diagnostics": [
                    "simulation", "genesis-diagnostics", "--association", str(missing),
                    "--association-sha256", sha, "--capture", str(missing),
                    "--capture-report", str(missing), "--deployment-plan", str(missing)],
                "genesis_virtual_replacement": [
                    "simulation", "genesis-virtual-replacement",
                    "--baseline-source", str(missing), "--baseline-artifacts", str(root),
                    "--candidate-source", str(missing), "--candidate-artifacts", str(root),
                    "--output", str(output), "--session-script", str(missing),
                    "--renode", str(missing), "--qemu", str(missing),
                    "--baseline-manifest-sha256", sha, "--candidate-manifest-sha256", sha,
                    "--session-script-sha256", sha, "--renode-sha256", sha,
                    "--qemu-sha256", sha, "--bridge", "br0", "--renode-tap", "rtap",
                    "--qemu-tap", "qtap"],
                "oaif6_can_binding": [
                    "oaif", "oaif6-can-binding", "--specification-dir", str(root),
                    "--verifier-dir", str(root), "--interpreter", sys.executable,
                    "--bundle", str(missing), "--bundle-sha256", sha, "--target", "CAN",
                    "--edition", "6", "--readings", str(missing), "--length", "8"],
                "oaif6_data_projection": [
                    "oaif", "oaif6-data-projection", "--specification-dir", str(root),
                    "--verifier-dir", str(root), "--interpreter", sys.executable,
                    "--bundle", str(missing), "--bundle-sha256", sha,
                    "--reading", str(missing), "--reading-sha256", sha,
                    "--target", "VSS", "--edition", "6", "--selector", "Vehicle.X"],
                "oaif6_candidate": [
                    "oaif", "oaif6-candidate", "--specification-dir", str(root),
                    "--verifier-dir", str(root), "--interpreter", sys.executable,
                    str(missing)],
            }
            for name, argv in sorted(probes.items()):
                with self.subTest(command=name):
                    completed = dispatch([str(arg) for arg in argv])
                    self.assertEqual(completed.returncode, 2,
                                     f"{name} must exit with the underlying refusal "
                                     f"code; stdout: {completed.stdout[:300]} "
                                     f"stderr: {completed.stderr[:300]}")
                    self.assertNotIn("Traceback", completed.stderr,
                                     f"{name} crashed instead of refusing")
                    payload = self._structured_or_named_refusal(name, completed)
                    self.assertTrue(payload,
                                    f"{name} refused without any reported reason")

    def _structured_or_named_refusal(self, name, completed):
        """Accept the module's own structured refusal JSON, else its named refusal line."""
        for stream in (completed.stdout, completed.stderr):
            for line in stream.splitlines():
                try:
                    value = json.loads(line)
                except ValueError:
                    continue
                if isinstance(value, dict) and value.get("status") == "REFUSED":
                    if "authority" in value:
                        # The candidate consumer serializes its authority block instead
                        # of an acceptance key; both are the module's own tokens.
                        self.assertEqual(value["authority"]["independent_review"], "NOT_RUN",
                                         f"{name}: structured refusal lost the module's "
                                         "independent_review NOT_RUN token")
                        self.assertEqual(value["authority"]["consumer_cutover"],
                                         "NOT_AUTHORIZED")
                    else:
                        self.assertEqual(value.get("acceptance"), "NOT RUN",
                                         f"{name}: structured refusal lost the module's "
                                         "acceptance NOT RUN token")
                    return value
        # Text refusals must still name the module's own documented refusal prefix.
        prefixes = {
            "genesis_deployment": "Genesis deployment allocation refused:",
            "genesis_virtual_replacement": "Genesis virtual replacement refused or incomplete:",
            "oaif6_can_binding": "OAIF virtual CAN binding refused:",
            "oaif6_data_projection": "OAIF data projection refused:",
            "genesis_diagnostics": "zarc.genesis-diagnostics-refusal/1",
        }
        text = completed.stderr or completed.stdout
        if name in prefixes:
            self.assertIn(prefixes[name], text,
                          f"{name} exited 2 without the underlying module's own "
                          f"refusal text {prefixes[name]!r}: {text[:300]}")
            return text
        return None


if __name__ == "__main__":
    unittest.main()
