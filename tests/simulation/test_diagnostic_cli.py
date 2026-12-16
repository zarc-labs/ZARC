"""Exercise offline diagnostic command entry points and input boundaries."""
# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.simulation import diagnostic_campaign, diagnostic_console, diagnostic_dashboard
from tests.simulation import test_diagnostic_session as sessions
from tests.simulation import test_diagnostic_campaign as campaigns


class DiagnosticCliTests(unittest.TestCase):
    def setUp(self):
        fixture = sessions.DiagnosticSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.paths = {}
        for name, value in (("topology", fixture.topology), ("coverage", fixture.coverage),
                            ("pins", fixture.pins), ("local-policy", {
                                "grants": {"local": ["body"]}, "max_sessions": 1,
                                "idle_ms": 10000, "lifetime_ms": 25000})):
            path = self.root / (name + ".json")
            path.write_text(json.dumps(value), encoding="utf-8")
            self.paths[name] = path
        self.capture = fixture.capture

    def args(self, output):
        flags = ["--capture", str(self.capture), "--variant", "baseline",
                 "--principal", "local", "--out", str(output)]
        for name, path in self.paths.items():
            flags.extend(["--" + name, str(path)])
        return flags

    def invoke(self, module, args):
        with patch("sys.argv", [module.__name__, *args]):
            module.main()

    def test_console_synthetic_and_recorded(self):
        out = self.root / "synthetic"
        self.invoke(diagnostic_console, ["--out", str(out)])
        self.assertEqual(json.loads((out / "report.json").read_text())["mode"], "SYNTHETIC_HOST")
        out = self.root / "recorded"
        self.invoke(diagnostic_console, self.args(out) + ["--mode", "recorded", "--role", "body"])
        report = json.loads((out / "report.json").read_text())
        self.assertEqual(report["mode"], "RECORDED_REPLAY")
        self.assertEqual(report["queries"]["inventory"]["role"], "body")
        self.assertEqual(report["queries"]["availability"]["current_health"], "UNKNOWN")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_console_rejects_mixed_incomplete_and_invalid_policy(self):
        out = self.root / "refused"
        cases = [["--out", str(out), "--principal", "local"],
                 ["--out", str(out), "--mode", "recorded"]]
        for flags in cases:
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                self.invoke(diagnostic_console, flags)
            self.assertEqual(exc.exception.code, 2)
        self.paths["local-policy"].write_text("{}", encoding="utf-8")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
            self.invoke(diagnostic_console, self.args(out) + ["--mode", "recorded", "--role", "body"])
        self.assertEqual(exc.exception.code, 2)
        self.assertFalse(out.exists())

    def test_dashboard_scoped_output_and_invalid_policy(self):
        out = self.root / "dashboard"
        self.invoke(diagnostic_dashboard, self.args(out) + ["--roles", "body"])
        report = json.loads((out / "report.json").read_text())
        data = diagnostic_dashboard.project(report, report["record_sha256"])
        self.assertEqual(set(data["roles"]), {"body"})
        self.assertTrue((out / "index.html").is_file())
        invalid = self.root / "invalid"
        self.paths["local-policy"].write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid local policy"):
            self.invoke(diagnostic_dashboard, self.args(invalid) + ["--roles", "body"])
        self.assertFalse(invalid.exists())

    def test_json_reader_bounds(self):
        missing = self.root / "missing"
        big = self.root / "oversized.json"
        big.write_bytes(b" " * (1024 * 1024 + 1))
        for path in (missing, self.root, big):
            with self.assertRaisesRegex(ValueError, "invalid or oversized JSON"):
                diagnostic_console.read_json(path)
        self.assertIsInstance(diagnostic_console.read_json(self.paths["pins"]), dict)

    def test_campaign_cli_with_generated_captures(self):
        fixture = campaigns.CampaignTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        # Upstream verifier and scene generator are mocked by the existing
        # fixture; CLI parsing, session construction and exports are real.
        self.paths["local-policy"].write_text(json.dumps(fixture.policy), encoding="utf-8")
        out = self.root / "campaign"
        flags = ["--bundle", str(fixture.bundle), "--manifest-sha256", fixture.pin,
                 "--source-commit", fixture.source, "--configuration-sha256", fixture.configuration_pin,
                 "--principal", "alice", "--roles", "body", "--topology", str(self.paths["topology"]),
                 "--coverage", str(self.paths["coverage"]), "--local-policy", str(self.paths["local-policy"])]
        nested = fixture.bundle / "nested"
        with self.assertRaisesRegex(ValueError, "outside source bundle"):
            self.invoke(diagnostic_campaign, flags + ["--out", str(nested)])
        self.assertFalse(nested.exists())
        self.invoke(diagnostic_campaign, flags + ["--out", str(out)])
        report = json.loads((out / "campaign.json").read_text())
        self.assertEqual(report["record"]["roles"], ["body"])
        self.assertEqual(len(report["record"]["cases"]), 4)
        self.assertEqual(len(list(out.rglob("index.html"))), 5)

if __name__ == "__main__":
    unittest.main()
