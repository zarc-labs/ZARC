# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.services.component_contract import compose


def component(cid, ports, dependencies=None):
    return {"schema": "zarc.component-contract/1", "id": cid, "release": "1.0.0",
            "ports": ports, "runnables": [{"id": "tick", "trigger": "periodic",
                "trigger_port": None, "period_ticks": 10, "deadline_ticks": 8, "execution_ticks": 2}],
            "allocation": {"ram_bytes": 100, "flash_bytes": 100, "cpu_permille": 20},
            "resources": [cid+".io"], "lifecycle": dict.fromkeys(("start","stop","pause","resume"),10),
            "dependencies": dependencies or [], "criticality": "noncritical",
            "failure_disposition": "stop", "state_schema_sha256": "a"*64, "maintainer": "owner"}


def port(direction):
    return {"id": direction, "direction": direction, "type_sha256": "b"*64,
            "required": direction == "in"}


class ComponentContractTests(unittest.TestCase):
    def setUp(self):
        self.a = component("producer", [port("out")])
        self.b = component("consumer", [port("in")], ["producer"])
        self.budgets = {"ram_bytes": 500, "flash_bytes": 500, "cpu_permille": 100}
        self.routes = [{"source": "producer", "out": "out", "destination": "consumer", "in": "in"}]

    def admit(self, components, routes, replacement=False):
        impl = {c["id"]: {"contract_sha256": sha256_object(c), "implementation_sha256":
                ("d" if replacement and c["id"]=="consumer" else "c")*64, "maintainer": "supplier"}
                for c in components}
        return compose(components, routes, impl, self.budgets)

    def test_standalone_and_two_components(self):
        self.assertEqual(self.admit([self.a], [])["order"], ["producer"])
        result = self.admit([self.b,self.a], self.routes)
        self.assertEqual(result["order"], ["producer","consumer"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_replace_implementation_identity(self):
        first = self.admit([self.a,self.b], self.routes)
        second = self.admit([self.a,self.b], self.routes, True)
        self.assertEqual(first["contracts"], second["contracts"])
        self.assertEqual(first["bindings_sha256"], second["bindings_sha256"])
        self.assertEqual(first["implementations"]["producer"], second["implementations"]["producer"])
        self.assertNotEqual(first["implementations"]["consumer"], second["implementations"]["consumer"])

    def test_duplicate_dependency_and_missing_endpoint(self):
        for components, routes in (([self.a,self.a], []), ([self.b], []), ([self.a,self.b], [])):
            with self.subTest(components=components):
                with self.assertRaises(ValueError):
                    self.admit(components, routes)

    def test_incompatible_port(self):
        self.b["ports"][0]["type_sha256"] = "e"*64
        with self.assertRaises(ValueError):
            self.admit([self.a,self.b],self.routes)

    def test_trigger_and_allocation(self):
        for key,value in (("trigger","unknown"),("execution_ticks",9)):
            bad=deepcopy(self.a)
            bad["runnables"][0][key]=value
            with self.assertRaises(ValueError):
                self.admit([bad], [])
        del self.a["allocation"]["ram_bytes"]
        with self.assertRaises(ValueError):
            self.admit([self.a], [])

    def test_budget_and_conflicting_resource(self):
        self.b["resources"]=self.a["resources"]
        with self.assertRaises(ValueError):
            self.admit([self.a,self.b], self.routes)
        self.b["resources"]=["other"]
        self.budgets["ram_bytes"]=199
        with self.assertRaises(ValueError):
            self.admit([self.a,self.b],self.routes)

if __name__ == "__main__":
    unittest.main()
