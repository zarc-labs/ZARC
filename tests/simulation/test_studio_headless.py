# SPDX-License-Identifier: Apache-2.0
"""Headless communication report and CLI admission regressions."""
from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.simulation.reference_studio import main, write_communication_report
from engineering.simulation.reference_topology import fingerprint


def envelope(campaign="COMPLETED"):
    record = {"schema": "zarc.studio-communication/1",
              "provider_campaign": campaign, "acceptance": "NOT RUN"}
    return {"report": record, "sha256": fingerprint(record)}


class HeadlessReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.output = self.directory / "report.json"

    def test_digest_bound_exclusive_publication(self):
        report = envelope()
        write_communication_report(self.output, report)
        self.assertEqual(json.loads(self.output.read_text()), report)
        with self.assertRaises(FileExistsError):
            write_communication_report(self.output, envelope("INCOMPLETE"))
        self.assertEqual(json.loads(self.output.read_text()), report)
        self.assertEqual(list(self.directory.iterdir()), [self.output])

    def test_failed_publication_leaves_no_partial_report(self):
        with patch("os.link", side_effect=OSError("publication unavailable")):
            with self.assertRaises(OSError):
                write_communication_report(self.output, envelope())
        self.assertEqual(list(self.directory.iterdir()), [])
        wrong = envelope()
        wrong["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            write_communication_report(self.output, wrong)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_invalid_cli_rejected_before_provider_execution(self):
        base = ["studio", "--in-memory", "--communication-report", str(self.output),
                "--flexray-probe", "unused", "--flexray-probe-sha256", "a" * 64]
        bad_options = (
            ["--recording", "host.json", "--recording-sha256", "b" * 64],
            ["--virtual-trace", "trace.jsonl"],
            ["--p01-captures", "capture", "--p01-guest", "guest.log"],
            ["--native-bundle", "bundle", "--native-sha256", "b" * 64],
            ["--native-geometry", "geometry.json"],
            ["--can-capture", "capture.json", "--can-capture-sha256", "b" * 64],
            ["--synchronized-capture", "campaign"],
            ["--communication-profile", "graph-virtual"],
            ["--communication-profile", "graph-regression"],
        )
        for options in bad_options:
            with self.subTest(options=options), patch("sys.argv", base + options), \
                    patch("engineering.simulation.studio_provider_inputs.native_flexray") as provider, \
                    patch("engineering.simulation.reference_studio.StudioRun") as studio, \
                    redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)
                provider.assert_not_called()
                studio.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_incomplete_campaign_is_retained_and_returns_nonzero(self):
        report = envelope("INCOMPLETE")
        with patch("sys.argv", ["studio", "--in-memory", "--communication-report", str(self.output)]), \
                patch("engineering.simulation.reference_studio.StudioRun") as studio, \
                patch("engineering.simulation.reference_studio.make_server") as server:
            studio.return_value.snapshot.return_value = {"communication": report}
            with self.assertRaises(SystemExit) as error:
                main()
            self.assertEqual(error.exception.code, 1)
            studio.return_value.run.assert_called_once()
            server.assert_not_called()
        self.assertEqual(json.loads(self.output.read_text()), report)

if __name__ == "__main__":
    unittest.main()
