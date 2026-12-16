"""Failure observations for the selected logical co-simulation master."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.cosim_master import GraphMaster, SCHEMA


class Participant:
    def __init__(self):
        self.fail_reset = False
        self.fail_step = False

    def reset(self):
        if self.fail_reset:
            raise RuntimeError("provider unavailable")
        return {"y": 0}

    def step(self, time_ms, step_ms, inputs):
        if self.fail_step:
            raise RuntimeError("provider unavailable")
        return {"y": inputs["u"] + 1}


def definition():
    return {"schema": SCHEMA, "step_ms": 10, "steps": 3,
            "components": {name: {"model": "fixture/1", "inputs": {"u": "unit"},
                                  "outputs": {"y": "unit"}} for name in ("a", "b")},
            "connections": [["a", "y", "b", "u"]]}


class FailureObservationTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = Participant(), Participant()
        self.external = {"a": {"u": 1}, "b": {}}

    def master(self, transport=None):
        return GraphMaster(definition(), {"a": self.a, "b": self.b}, transport=transport)

    def test_failed_grant_identifies_participant_and_logical_time(self):
        master = self.master()
        self.assertIsNone(master.failure)
        master.start()
        master.step(self.external)
        self.b.fail_step = True
        with self.assertRaises(RuntimeError):
            master.step(self.external)
        self.assertEqual(master.state, "INVALID")
        self.assertEqual(master.index, 1)
        self.assertEqual(master.failure, {"phase": "PARTICIPANT_STEP", "component": "b",
                                          "epoch": 0, "sequence": 1, "logical_time_ms": 10})
        master.failure["component"] = "changed"
        self.assertEqual(master.failure["component"], "b")
        with self.assertRaises(ValueError):
            master.report()
        self.b.fail_step = False
        master.reset()
        self.assertIsNone(master.failure)
        master.start()
        self.assertEqual(master.step(self.external)["epoch"], 1)

    def test_transport_failure_has_receiver_and_does_not_advance(self):
        def unavailable(route, sequence, value):
            raise OSError("transport unavailable")
        master = self.master(unavailable)
        master.start()
        with self.assertRaises(OSError):
            master.step(self.external)
        self.assertEqual(master.state, "INVALID")
        self.assertEqual(master.index, 0)
        self.assertEqual(master.failure, {"phase": "TRANSPORT", "component": "b",
                                          "epoch": 0, "sequence": 0, "logical_time_ms": 0})

    def test_reset_failure_and_input_refusal_are_distinct(self):
        master = self.master()
        master.start()
        with self.assertRaises(ValueError):
            master.step({})
        self.assertEqual(master.state, "RUNNING")
        self.assertIsNone(master.failure)
        self.b.fail_reset = True
        with self.assertRaises(RuntimeError):
            master.reset()
        self.assertEqual(master.state, "INVALID")
        self.assertEqual(master.failure, {"phase": "PARTICIPANT_RESET", "component": "b",
                                          "epoch": 1, "sequence": 0, "logical_time_ms": 0})
        self.b.fail_reset = False
        master.reset()
        self.assertIsNone(master.failure)
        self.assertEqual(master.state, "CONFIGURED")


if __name__ == "__main__":
    unittest.main()
