# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from hashlib import sha256
from engineering.simulation.reference_graph_campaign import run_reference_graph
from engineering.simulation.reference_topology import fingerprint


class Model:
    def __init__(self):
        self.resets = 0

    def reset(self):
        self.resets += 1
        return {"y": 0}

    def step(self, time_ms, step_ms, inputs):
        return {"y": inputs["u"] + 1}


class ReferenceGraphTests(unittest.TestCase):
    def setUp(self):
        self.firmware = {"a": b"sensor fixture", "b": b"gateway fixture", "c": b"host fixture"}
        def profile(id, provider, protocols, caps, pairs):
            return dict(id=id, provider=provider, processor="fixture", os="fixture", target=id,
                        firmware_sha256=sha256(self.firmware[id]).hexdigest(),
                        capabilities=caps, protocols=protocols, route_pairs=pairs)
        self.catalog = dict(schema="zarc.virtual-profile-catalog/1", protocols=["canfd", "ethernet"],
                            profiles=[profile("a", "renode", ["canfd"], ["sensor"], []),
                                      profile("b", "renode", ["canfd", "ethernet"], ["gateway"], [["canfd", "ethernet"]]),
                                      profile("c", "qemu", ["ethernet"], ["observe"], [])])
        self.topology = dict(schema="zarc.reference-topology/1", id="graph", catalog_sha256=fingerprint(self.catalog),
                             ecus=[dict(id=i, profile=i, capabilities=p["capabilities"]) for i,p in zip("abc",self.catalog["profiles"])],
                             networks=[dict(id="bus", protocol="canfd", members=["a", "b"]),
                                       dict(id="net", protocol="ethernet", members=["b", "c"])],
                             routes=[dict(id="ab", source="a", destination="b", networks=["bus"], gateways=[]),
                                     dict(id="ac", source="a", destination="c", networks=["bus", "net"], gateways=["b"])])
        connections = [["a", "y", "b", "u"], ["a", "y", "c", "u"]]
        self.campaign = dict(schema="zarc.reference-graph-campaign/1", topology_sha256=fingerprint(self.topology),
                             graph=dict(schema="zarc.cosim-graph/1", step_ms=10, steps=3,
                                        components={i: dict(model="fixture", inputs={"u":"unit"}, outputs={"y":"unit"}) for i in "abc"},
                                        connections=connections),
                             route_bindings=[dict(connection=c, route=r) for c,r in zip(connections,["ab","ac"])],
                             stimuli=[{"a":{"u":i},"b":{},"c":{}} for i in (3,5,7)])
        self.models = {i: Model() for i in "abc"}

    def run_graph(self, **overrides):
        pins = dict(expected_topology_sha256=fingerprint(self.topology), expected_catalog_sha256=fingerprint(self.catalog),
                    expected_campaign_sha256=fingerprint(self.campaign))
        return run_reference_graph(self.topology,self.catalog,self.campaign,self.firmware,self.models,**{**pins,**overrides})

    def test_functional_execution_and_replay(self):
        original = copy.deepcopy(self.campaign)
        result = self.run_graph()
        record = result["record"]
        self.assertEqual([f["outputs"]["c"]["y"] for f in record["graph_run"]["record"]["frames"]], [1,5,7])
        self.assertEqual(record["functional_execution"], "COMPLETED")
        self.assertEqual(record["native_execution"], "NOT RUN")
        self.assertEqual(record["wire_execution"], "NOT RUN")
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(result["record_sha256"],fingerprint(record))
        self.assertEqual(result,self.run_graph())
        self.assertEqual(self.campaign,original)

    def test_reset_cannot_change_admitted_stimuli(self):
        expected = self.run_graph()
        original_reset = self.models["a"].reset

        def reset():
            self.campaign["stimuli"][0]["a"]["u"] = 999
            return original_reset()

        self.models["a"].reset = reset
        self.assertEqual(self.run_graph(), expected)

    def test_observer_cannot_change_admitted_route_or_firmware_identity(self):
        expected = self.run_graph()

        def observe(frame):
            self.campaign["route_bindings"].clear()
            self.catalog["profiles"][0]["firmware_sha256"] = "0" * 64

        self.assertEqual(self.run_graph(observer=observe), expected)

    def test_route_mismatch_refused_before_execution(self):
        self.campaign["route_bindings"][1]["route"]="ab"
        with self.assertRaisesRegex(ValueError,"route endpoints"):
            self.run_graph()
        self.assertTrue(all(m.resets==0 for m in self.models.values()))

    def test_firmware_bytes_and_inventory(self):
        self.firmware["a"]=b"different"
        with self.assertRaisesRegex(ValueError,"firmware artifact"):
            self.run_graph()
        self.firmware.pop("a")
        with self.assertRaisesRegex(ValueError,"firmware inventory"):
            self.run_graph()

    def test_campaign_pin_and_missing_routes(self):
        with self.assertRaisesRegex(ValueError,"campaign identity"):
            self.run_graph(expected_campaign_sha256="0"*64)
        self.campaign["route_bindings"].pop()
        with self.assertRaisesRegex(ValueError,"route binding inventory"):
            self.run_graph()

    def test_invalid_last_stimulus_refused_before_reset(self):
        self.campaign["stimuli"][-1]["a"]["u"]=True
        with self.assertRaisesRegex(ValueError,"stimulus port"):
            self.run_graph()
        self.assertTrue(all(m.resets==0 for m in self.models.values()))

    def test_missing_ecu_and_participant(self):
        self.models.pop("c")
        with self.assertRaisesRegex(ValueError,"participant inventory"):
            self.run_graph()
        self.campaign["graph"]["components"]["d"]=self.campaign["graph"]["components"]["a"]
        with self.assertRaisesRegex(ValueError,"every selected ECU"):
            self.run_graph()

    def test_participant_failure_no_completed_record(self):
        def fail(*args):
            raise RuntimeError("fixture unavailable")
        self.models["c"].step=fail
        with self.assertRaisesRegex(RuntimeError,"fixture unavailable"):
            self.run_graph()

if __name__ == "__main__":
    unittest.main()
