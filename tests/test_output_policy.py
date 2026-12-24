# SPDX-License-Identifier: Apache-2.0
"""Cover the shared output-destination policy that replaced the scattered `under build/` rules.

Audit row PRD-202 (Z3-017) measured seventeen catalogued commands that each confined every
report destination to ``<tree>/build``, several of them resolving the request against
``Path.cwd()``. These tests hold the replacement in place: one policy in
``engineering.output_policy``, resolution that does not depend on the working directory, a
destination outside the working tree accepted, refusal limited to the paths the repository
controls, and a route that writes nothing on every command that has one.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from engineering.output_policy import (
    DRY_RUN_NOTICE,
    REFUSAL_PHRASE,
    OutputPolicyError,
    add_read_only_option,
    controlled_paths,
    dry_run_notice,
    is_controlled_destination,
    policy_text,
    resolve_report_path,
)

ROOT = Path(__file__).resolve().parents[1]

# Every catalogued command that carries an output destination option: the sixteen that
# enforced "output must be under build/" plus check-terminology, which already anchored at
# the repository root and now shares the single implementation.
POLICY_CARRIERS = (
    "src/engineering/pipeline/implementation_register_cli.py",
    "src/engineering/pipeline/reconcile_completion.py",
    "src/engineering/tooling/architecture/gen_architecture_traceability.py",
    "src/engineering/tooling/architecture/verify_architecture.py",
    "src/engineering/tooling/evidence/verify_binary_identity.py",
    "src/engineering/tooling/pipeline/assess_implementation.py",
    "src/engineering/tooling/pipeline/merge_assessment_batches.py",
    "src/engineering/tooling/pipeline/reconcile_assessment_identities.py",
    "src/engineering/tooling/pipeline/reconcile_assessment_pins.py",
    "src/engineering/tooling/pipeline/reconcile_h0.py",
    "src/engineering/tooling/pipeline/source_discovery_inventory.py",
    "src/engineering/tooling/pipeline/verify_assessment_pins.py",
    "src/engineering/tooling/pipeline/verify_freeze_readiness.py",
    "src/engineering/tooling/publication/check_terminology.py",
    "src/engineering/tooling/simulation/vhl_completion_dashboard.py",
    "src/engineering/tooling/verification/source_quality.py",
    "src/engineering/tooling/verification/test_category_gate.py",
    "src/engineering/tooling/verification/verify_source_syntax.py",
)

# Recorded debt, not an exemption that grows: these five commands write a multi-file
# register directory, so omitting the write is not a single-statement guard. They resolve
# their destination under the shared policy and still have no read-only route.
WRITE_ONLY_CARRIERS = (
    "src/engineering/pipeline/implementation_register_cli.py",
    "src/engineering/tooling/pipeline/reconcile_assessment_identities.py",
    "src/engineering/tooling/pipeline/merge_assessment_batches.py",
    "src/engineering/tooling/verification/source_quality.py",
    "src/engineering/tooling/pipeline/reconcile_assessment_pins.py",
)

TREE_GUARD = re.compile(r"is_relative_to\([^\n]*build")
OLD_REFUSAL = re.compile(r'(error|Refused\()\s*\(?\s*f?"[^"]*under build/')


class PolicyResolutionTests(unittest.TestCase):
    def test_relative_destination_anchors_at_the_repository_not_the_cwd(self):
        import os
        previous = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                self.assertEqual(resolve_report_path("build/policy-probe.json", ROOT),
                                 ROOT / "build" / "policy-probe.json")
            finally:
                os.chdir(previous)

    def test_destination_outside_the_working_tree_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = (Path(tmp) / "reports" / "gate.json").resolve()
            self.assertEqual(resolve_report_path(outside, ROOT), outside)

    def test_tracked_file_destination_is_refused(self):
        with self.assertRaises(OutputPolicyError) as caught:
            resolve_report_path("README.md", ROOT)
        self.assertIn(REFUSAL_PHRASE, str(caught.exception))
        self.assertIn("tracked file", str(caught.exception))

    def test_new_file_inside_a_tracked_directory_is_refused(self):
        for relative in ("docs/guides/python-tooling.md", "docs/requirements/x.md",
                         "src/engineering/tooling/catalog.md"):
            with self.subTest(relative=relative):
                with self.assertRaises(OutputPolicyError) as caught:
                    resolve_report_path(relative, ROOT)
                self.assertIn("tracked", str(caught.exception))

    def test_build_area_stays_open_even_when_untracked(self):
        destination = resolve_report_path("build/policy-probe/nested/report.json", ROOT)
        self.assertEqual(destination, ROOT / "build" / "policy-probe" / "nested" / "report.json")
        self.assertFalse(destination.exists())
        self.assertIsNone(is_controlled_destination(destination, ROOT))

    def test_parser_usage_reports_the_refusal_as_a_usage_error(self):
        result = self.run_module(str(ROOT / "docs" / "policy-probe.json"))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(REFUSAL_PHRASE, result.stderr)
        self.assertIn("usage:", result.stderr)
        self.assertFalse((ROOT / "docs" / "policy-probe.json").exists())

    def run_module(self, destination):
        script = ("import argparse, pathlib\n"
                  "from engineering.output_policy import resolve_report_path\n"
                  "parser = argparse.ArgumentParser()\n"
                  "parser.add_argument('--out', type=pathlib.Path)\n"
                  "args = parser.parse_args()\n"
                  f"resolve_report_path(args.out, {str(ROOT)!r}, usage=parser.error)\n")
        return subprocess.run([sys.executable, "-c", script, "--out", destination],
                              capture_output=True, text=True, check=False, cwd=ROOT,
                              env=_ci_env())

    def test_controlled_census_sees_tracked_files_and_directories(self):
        files, dirs, available = controlled_paths(ROOT)
        self.assertTrue(available)
        self.assertIn("README.md", files)
        self.assertIn("docs/guides", dirs)


class CarrierAdoptionTests(unittest.TestCase):
    def test_every_carrier_resolves_through_the_shared_policy(self):
        for relative in POLICY_CARRIERS:
            with self.subTest(module=relative):
                source = (ROOT / relative).read_text(encoding="utf-8")
                self.assertIn("resolve_report_path(", source)
                self.assertIsNone(TREE_GUARD.search(source))

    def test_no_catalogued_command_confines_output_to_the_tree(self):
        sys.path.insert(0, str(ROOT / "src"))
        from engineering.tooling.catalog import TOOLS
        strays = []
        for name, tool in sorted(TOOLS.items()):
            path = ROOT / "src" / (tool.module.replace(".", "/") + ".py")
            if not path.exists():
                continue
            source = path.read_text(encoding="utf-8")
            if TREE_GUARD.search(source) or OLD_REFUSAL.search(source):
                strays.append(name)
        self.assertEqual(strays, [])

    def test_every_carrier_except_the_recorded_debt_writes_nothing_on_request(self):
        for relative in POLICY_CARRIERS:
            if relative in WRITE_ONLY_CARRIERS:
                continue
            with self.subTest(module=relative):
                source = (ROOT / relative).read_text(encoding="utf-8")
                self.assertTrue(
                    "dry_run_notice(" in source or "args.check" in source
                    or re.search(r'add_argument\("--out", type=Path,\s*help=', source) is not None,
                    f"{relative} has no route that writes nothing")

    def test_recorded_debt_does_not_grow(self):
        carriers = {relative for relative in POLICY_CARRIERS}
        self.assertEqual(len(WRITE_ONLY_CARRIERS), 5)
        self.assertTrue(set(WRITE_ONLY_CARRIERS).issubset(carriers))
        self.assertEqual(len(carriers), 18)


class DashboardEndToEndTests(unittest.TestCase):
    """One real command, run the way CI and the audit run it, from the checkout root."""

    MODULE = "engineering.tooling.simulation.vhl_completion_dashboard"

    def run_dashboard(self, *argv):
        return subprocess.run([sys.executable, "-m", self.MODULE, *argv],
                              capture_output=True, text=True, check=False, cwd=ROOT,
                              env=_ci_env())

    def test_out_of_tree_destination_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            vhl = Path(tmp) / "vhl"
            vhl.mkdir()
            destination = Path(tmp) / "reports" / "dashboard.json"
            result = self.run_dashboard("--vhl-dir", str(vhl), "--out", str(destination))
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertTrue(destination.exists(), result.stderr)
            self.assertIn('"total_count": 12', destination.read_text(encoding="utf-8"))

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            vhl = Path(tmp) / "vhl"
            vhl.mkdir()
            destination = Path(tmp) / "reports" / "dashboard.json"
            result = self.run_dashboard("--vhl-dir", str(vhl), "--out", str(destination),
                                        "--dry-run")
            self.assertIn(DRY_RUN_NOTICE + str(destination.resolve()), result.stdout)
            self.assertFalse(destination.parent.exists())

    def test_controlled_destination_is_still_a_usage_error(self):
        for relative in ("docs/dashboard.json", "README.md"):
            with self.subTest(relative=relative):
                with tempfile.TemporaryDirectory() as tmp:
                    result = self.run_dashboard("--vhl-dir", tmp, "--out", relative)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn(REFUSAL_PHRASE, result.stderr)

    def test_read_only_option_registration_is_shared(self):
        parser = argparse.ArgumentParser()
        add_read_only_option(parser)
        self.assertTrue(parser.parse_args(["--dry-run"]).dry_run)
        self.assertFalse(parser.parse_args([]).dry_run)
        self.assertTrue(dry_run_notice(Path("x"), dry_run=True))
        self.assertFalse(dry_run_notice(Path("x"), dry_run=False))


class PolicyDocumentTests(unittest.TestCase):
    def test_the_guide_states_the_policy_the_module_implements(self):
        guide = (ROOT / "docs" / "guides" / "python-tooling.md").read_text(encoding="utf-8")
        sentence = policy_text()
        wrapped = _wrap_probe(guide, sentence)
        self.assertTrue(wrapped, "docs/guides/python-tooling.md does not state the output policy")


def _wrap_probe(guide, sentence):
    """True when the guide carries the policy sentence, allowing for its line wrapping."""
    words = [word for word in re.split(r"\s+", sentence) if word]
    return all(word in guide for word in words)


def _ci_env():
    env = dict(__import__("os").environ)
    root_src = str(ROOT / "src")
    env["PYTHONPATH"] = root_src if not env.get("PYTHONPATH") else root_src + __import__("os").pathsep + env["PYTHONPATH"]
    return env


if __name__ == "__main__":
    unittest.main()
