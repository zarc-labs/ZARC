"""Graph master verifies deterministic feedback, units, invalidation and reset."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.cosim_master import GraphMaster, SCHEMA, validate_graph


class Integrator:
    def reset(self):
        self.y = 0
        return {"y": self.y}

    def step(self, time_ms, step_ms, inputs):
        self.y += inputs["u"] * step_ms
        return {"y": self.y}


class Gain:
    def reset(self):
        return {"y": 2}

    def step(self, time_ms, step_ms, inputs):
        return {"y": 2 - inputs["u"]}


class Failure(Gain):
    def step(self, time_ms, step_ms, inputs):
        raise RuntimeError("participant unavailable")


def graph():
    return {"schema": SCHEMA, "step_ms": 1, "steps": 3,
            "components": {"plant": {"model": "integrator/1", "inputs": {"u": "unit"}, "outputs": {"y": "unit"}},
                           "control": {"model": "gain/1", "inputs": {"u": "unit"}, "outputs": {"y": "unit"}}},
            "connections": [["control", "y", "plant", "u"], ["plant", "y", "control", "u"]]}


class GraphMasterTests(unittest.TestCase):
    def test_feedback_and_replay(self):
        master = GraphMaster(graph(), {"plant": Integrator(), "control": Gain()})
        def run():
            master.start()
            return [master.step({"plant": {}, "control": {}}) for _ in range(3)]
        first = run()
        self.assertEqual([f["outputs"]["plant"]["y"] for f in first], [2, 4, 4])
        self.assertEqual([f["outputs"]["control"]["y"] for f in first], [2, 0, -2])
        self.assertEqual(master.report()["record"]["acceptance"], "NOT RUN")
        first[0]["outputs"]["plant"]["y"] = -100
        self.assertEqual(master.report()["record"]["frames"][0]["outputs"]["plant"]["y"], 2)
        master.reset()
        second = run()
        self.assertEqual([f["outputs"] for f in second], [f["outputs"] for f in master.report()["record"]["frames"]])
        self.assertEqual(second[0]["epoch"], 1)
        self.assertEqual([f["outputs"]["plant"]["y"] for f in second], [2, 4, 4])

    def test_graph_identity_stays_bound_to_admitted_definition(self):
        from engineering.local_exchange.serialization import sha256_object
        definition = graph()
        expected = sha256_object(definition)
        master = GraphMaster(definition, {"plant": Integrator(), "control": Gain()})
        definition["steps"] = 1
        master.graph["steps"] = 1
        master.graph["connections"].clear()
        self.assertEqual(master.graph, graph())
        with self.assertRaises(AttributeError):
            master.graph = definition
        with self.assertRaises(AttributeError):
            master.identity = "0" * 64
        master.start()
        frames = [master.step({"plant": {}, "control": {}}) for _ in range(3)]
        self.assertEqual([frame["outputs"]["plant"]["y"] for frame in frames], [2, 4, 4])
        self.assertEqual(master.report()["record"]["graph_sha256"], expected)
        master.reset()
        self.assertEqual(master.graph, graph())
        self.assertEqual(master.identity, expected)

    def test_retained_observations_are_detached(self):
        master = GraphMaster(graph(), {"plant": Integrator(), "control": Gain()})
        master.prior["control"]["y"] = -100
        master.start()
        first = master.step({"plant": {}, "control": {}})
        self.assertEqual(first["outputs"]["plant"]["y"], 2)
        master.frames[0]["outputs"]["plant"]["y"] = -100
        master.frames.clear()
        master.prior["plant"]["y"] = -100
        with self.assertRaises(AttributeError):
            master.frames = []
        with self.assertRaises(AttributeError):
            master.prior = {}
        second = master.step({"plant": {}, "control": {}})
        third = master.step({"plant": {}, "control": {}})
        self.assertEqual([second["outputs"]["plant"]["y"],
                          third["outputs"]["plant"]["y"]], [4, 4])
        retained = master.report()["record"]["frames"]
        self.assertEqual([frame["outputs"]["plant"]["y"] for frame in retained],
                         [2, 4, 4])
        master.reset()
        self.assertEqual(master.frames, [])
        self.assertEqual(master.prior["control"]["y"], 2)
        self.assertEqual(len(retained), 3)

    def test_unit_and_multiple_driver_refusal(self):
        for change in ("unit", "driver"):
            candidate = graph()
            if change == "unit":
                candidate["components"]["plant"]["inputs"]["u"] = "other"
            else:
                candidate["connections"].append(["plant", "y", "plant", "u"])
            with self.assertRaises(ValueError):
                validate_graph(candidate)

    def test_failed_grant_invalidates(self):
        master = GraphMaster(graph(), {"plant": Integrator(), "control": Failure()})
        master.start()
        with self.assertRaises(RuntimeError):
            master.step({"plant": {}, "control": {}})
        self.assertEqual(master.state, "INVALID")
        with self.assertRaises(ValueError):
            master.report()
        with self.assertRaises(ValueError):
            master.step({"plant": {}, "control": {}})

    def test_external_input_and_admission(self):
        candidate = graph()
        candidate["connections"] = [["plant", "y", "control", "u"]]
        master = GraphMaster(candidate, {"plant": Integrator(), "control": Gain()})
        master.start()
        for value in (True, float("nan")):
            with self.assertRaises(ValueError):
                master.step({"plant": {"u": value}, "control": {}})
        self.assertEqual(master.step({"plant": {"u": 3}, "control": {}})["outputs"]["plant"]["y"], 3)
        with self.assertRaises(ValueError):
            GraphMaster(graph(), {"plant": Integrator()})


if __name__ == "__main__":
    unittest.main()
