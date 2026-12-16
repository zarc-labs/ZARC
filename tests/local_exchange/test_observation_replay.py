# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.local_exchange.observation_replay import replay
from engineering.local_exchange.serialization import sha256_object


class ObservationReplayTests(unittest.TestCase):
    def setUp(self):
        self.record = dict(schema="zarc.incident-observations/1", incident_id="SYN-1",
                           recorder=dict(id="fixture", version="1", record_ref="R1",
                                         record_sha256="a"*64),
                           clock=dict(id="logical", ticks_per_second=1000),
                           observations=[
                               dict(id="first", tick=50, valid=True, value=42),
                               dict(id="private", image="not-exported"),
                               dict(id="invalid", tick=52, valid=False, value=None),
                               dict(id="last", tick=54, valid=True, value=-7)])
        self.policy = dict(schema="zarc.incident-disclosure/1", id="P1", purpose="regression",
                           record_sha256=sha256_object(self.record),
                           approved_stimuli=["first", "invalid", "last"],
                           model=dict(id="observation-fixture", version="1", sha256="b"*64,
                                      limitations=["Synthetic logical time only."]))

    def run_replay(self, binding="json"):
        return replay(self.record, self.policy, authorized_policy_sha256=sha256_object(self.policy),
                      binding=binding, max_age=2)

    def test_selected_samples_replayed_and_invalid_hidden(self):
        before = copy.deepcopy((self.record, self.policy))
        json_result = self.run_replay()
        cbor_result = self.run_replay("cbor")
        expected = [
            dict(id="first", relative_tick=0, generation=0, outcome="ACCEPTED",
                 status="AVAILABLE", origin="fixture", value=42),
            dict(id="invalid", relative_tick=2, generation=1, outcome="ACCEPTED",
                 status="INVALID_QUALITY", origin="fixture", value=None),
            dict(id="last", relative_tick=4, generation=2, outcome="ACCEPTED",
                 status="AVAILABLE", origin="fixture", value=-7)]
        self.assertEqual(json_result["body"]["outputs"], expected)
        self.assertEqual(cbor_result["body"]["outputs"], expected)
        # A replay is a fixture, never a live capture, in every reported row.
        self.assertEqual({row["origin"] for row in json_result["body"]["outputs"]}, {"fixture"})
        self.assertEqual(json_result, self.run_replay())
        self.assertEqual(json_result["sha256"], sha256_object(json_result["body"]))
        self.assertEqual(json_result["body"]["acceptance"], "NOT RUN")
        self.assertNotIn("not-exported", str(json_result))
        self.assertEqual(before, (self.record, self.policy))

    def test_refuses_missing_or_unsupported_stimuli(self):
        self.policy["approved_stimuli"].append("missing")
        with self.assertRaises(ValueError):
            self.run_replay()
        self.policy["approved_stimuli"].pop()
        self.record["observations"][0]["value"] = True
        self.policy["record_sha256"] = sha256_object(self.record)
        with self.assertRaises(ValueError):
            self.run_replay()

    def test_refuses_changed_record_and_policy_pin(self):
        pin = sha256_object(self.policy)
        self.record["observations"][0]["value"] = 99
        with self.assertRaises(ValueError):
            self.run_replay()
        self.policy["record_sha256"] = sha256_object(self.record)
        with self.assertRaises(ValueError):
            replay(self.record, self.policy, authorized_policy_sha256=pin,
                   binding="json", max_age=2)

if __name__ == "__main__":
    unittest.main()
