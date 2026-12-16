
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import sha256_file, write_json
from engineering.simulation.multi_telemetry import stream
from engineering.simulation.provider import ROLES
from simulation.vehicle.interface_observations import interface_observations
from tests.simulation.test_provider import synthetic


class InterfaceObservationTests(unittest.TestCase):
    def fixture(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        # Subscribe before synthetic bytes arrive; existing files are replay.
        subscription = stream(folder / "a", "baseline", True)
        for run in ("a", "b"):
            (folder / run).mkdir()
            for role in ROLES:
                (folder / run / f"{role}.uart").write_bytes(synthetic(role))
        (folder / "robot.xml").write_text(
            '<robot><suite><test name="Run A Native Four Node Scenario"><status status="PASS" /></test>'
            '<test name="Run B Native Four Node Scenario"><status status="PASS" /></test></suite></robot>',
            encoding="utf-8",
        )
        write_json(folder / "provenance.json", {
            "source_commit": "a" * 40, "variant": "baseline",
            "robot_sha256": sha256_file(folder / "robot.xml"),
        })
        rows = list(subscription)
        self.assertEqual({row["mode"] for row in rows}, {"LIVE_CAPTURE"})
        single = [{**row["observation"], "mode": row["mode"], "environment": row["environment"],
                   "quality": row["quality"], "acceptance": row["acceptance"]}
                  for row in rows if row["role"] == "body" and row["observation"] is not None]
        for name, selected in (("live.sse", single), ("multi-live.sse", rows)):
            (folder / name).write_text(
                "".join(f"data: {json.dumps(row)}\n\n" for row in selected) + "event: done\ndata: {}\n\n",
                encoding="utf-8",
            )
        return folder

    def test_scoped_report_binds_raw_files_and_preserves_acceptance_state(self):
        folder = self.fixture()
        report = interface_observations(folder, "baseline", "a" * 40)
        self.assertEqual({row["interface_id"] for row in report["observations"]},
                         {"INT-016", "INT-017", "INT-025"})
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["accepted_interface_contracts"], 0)
        for row in report["observations"]:
            for name, digest in row["raw_sha256"].items():
                self.assertEqual(digest, sha256_file(folder / name))

    def test_wrong_revision_and_changed_live_observation_fail(self):
        folder = self.fixture()
        with self.assertRaisesRegex(ValueError, "revision or variant mismatch"):
            interface_observations(folder, "baseline", "b" * 40)
        path = folder / "live.sse"
        path.write_text(path.read_text(encoding="utf-8").replace('"duty": 50', '"duty": 49'), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "differs from native"):
            interface_observations(folder, "baseline", "a" * 40)

if __name__ == "__main__":
    unittest.main()
