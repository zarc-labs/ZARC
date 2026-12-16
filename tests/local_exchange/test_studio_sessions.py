"""Scoped Studio integration tests; no GUI or native execution."""
# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from engineering.local_exchange import studio_sessions as sessions
from engineering.local_exchange.studio_capture_view import ROLES
from engineering.local_exchange.studio_run_acquisition import RunAcquisition


class StudioSessionTests(unittest.TestCase):
    def workspace(self):
        return {"schema": "zarc.studio-functional-workspace/1", "source_commit": "a" * 40,
                "configuration": [{"id": "body", "isa": "arm", "memory_bytes": 64,
                                   "peripherals": {"lamp": "gpio"}}],
                "events": [{"tick": 1, "ecu": "body", "port": "lamp", "value": 1},
                           {"tick": 2, "ecu": "body", "port": "lamp", "value": 0}]}

    def test_functional_lifecycle(self):
        session = sessions.functional_session(self.workspace(), "a" * 40)
        self.assertEqual(session.observe()["state"], "CONFIGURED")
        session.start()
        self.assertEqual(session.step()["observation"]["provider_observation"]["values"]["body"]["lamp"], 1)
        session.stop()
        with self.assertRaises(ValueError):
            session.step()
        session.start()
        self.assertEqual(session.step()["observation"]["provider_observation"]["values"]["body"]["lamp"], 0)
        session.stop()
        self.assertEqual(session.reset()["provider_observation"]["pending"], 0)

    def test_invalid_workspace(self):
        with self.assertRaises(ValueError):
            sessions.functional_session(self.workspace(), "b" * 40)
        data = self.workspace()
        data["events"][0]["value"] = 2
        with self.assertRaises(ValueError):
            sessions.functional_session(data, "a" * 40)

    @patch.object(sessions, "ProviderSession")
    @patch.object(sessions.studio, "read", side_effect=[{"topology": 1}, {"coverage": 2}, {"pins": 3}])
    def test_recorded_delegation(self, read, provider):
        self.assertIs(sessions.recorded_session("root", "capture", "baseline", "pins"),
                      provider.return_value)
        provider.return_value.configure.assert_called_once_with("recorded", {
            "topology": {"topology": 1}, "coverage": {"coverage": 2},
            "capture": Path("capture"), "variant": "baseline", "expected_digests": {"pins": 3}})

    def test_capture_is_provisional_until_complete(self):
        def row(role, marker, event=None):
            return {"schema": "zarc.multi-ecu-observation/1", "mode": "LIVE_CAPTURE",
                    "variant": "baseline", "environment": "SIL", "role": role,
                    "clock_domain": role + ".device-uptime", "reverse_authority": False,
                    "quality": "UNVERIFIED_OBSERVATION", "acceptance": "NOT RUN",
                    "lifecycle": marker, "observation": event}
        first = row("body", "READY")
        seen = []
        def broken(*args):
            yield first
            raise ValueError("capture changed")
        with patch.object(sessions, "stream", broken), self.assertRaises(ValueError):
            sessions.capture_observations("capture", "baseline", True, seen.append)
        self.assertEqual(seen, [first])
        complete = []
        for role in ROLES:
            complete.append(row(role, "READY"))
            if role == "gateway":
                complete.append(row(role, "REJECTED_MALFORMED_FIXTURE"))
            complete.extend(row(role, None, {"role": role, "sequence": i,
                "device_uptime_ms": i+1, "button": i == 1, "duty": 50 if role == "body" and i == 1 else 0})
                for i in range(3))
            complete.append(row(role, "DONE"))
        acquisition = RunAcquisition("capture-1", {role: role + ".device-uptime" for role in ROLES})
        with patch.object(sessions, "stream", return_value=iter(complete)):
            result = sessions.capture_observations("capture", "baseline", True,
                lambda observed: observed.clear(), acquisition=acquisition)
        self.assertEqual(acquisition.snapshot()["freshness"], "HISTORICAL")
        self.assertEqual(len(acquisition.snapshot()["observations"]), len(complete))
        self.assertEqual(result["record"]["observations"], complete)
        broken_acquisition = RunAcquisition("capture-2", {role: role + ".device-uptime" for role in ROLES})
        with patch.object(sessions, "stream", broken), self.assertRaises(ValueError):
            sessions.capture_observations("capture", "baseline", True, acquisition=broken_acquisition)
        self.assertEqual(broken_acquisition.snapshot()["freshness"], "STALE")
        self.assertEqual(result["record"]["source_authentication"], "NOT VERIFIED")
        self.assertEqual(result["record"]["native_execution"], "NOT RUN")

    def test_recorded_frames_reject_invalid_sequences(self):
        for records in ([], [{"sequence": 1}], [{"sequence": 0}, {"sequence": 2}],
                        [{"sequence": True}], [{"sequence": -1}]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                sessions.recorded_frames({"extras": {"observations": records}})

    @patch.object(sessions, "render_viewer", return_value="<html>replay</html>")
    def test_replay_new_only(self, render):
        scene = {"extras": {"observations": [{"sequence": 0, "value": 1},
                                               {"sequence": 1, "value": 2},
                                               {"sequence": 2, "value": 3},
                                               {"sequence": 3, "value": 4}]}}
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "view.html"
            sessions.write_replay(output, scene)
            self.assertEqual(output.read_text(), "<html>replay</html>")
            self.assertEqual(render.call_args.args[1][1]["signals"], [{"sequence": 1, "value": 2}])
            self.assertEqual(len(render.call_args.args[1]), 4)
            with self.assertRaises(FileExistsError):
                sessions.write_replay(output, scene)


if __name__ == "__main__":
    unittest.main()
