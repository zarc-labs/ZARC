# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.reference_topology import fingerprint
from engineering.simulation.studio_topology_editor import TopologyEditor


class TopologyEditorTests(unittest.TestCase):
    def editor(self):
        profile = {"id":"p","provider":"renode","processor":"arm","os":"zephyr",
                   "target":"board","firmware_sha256":"a"*64,"capabilities":["io"],
                   "protocols":["canfd"],"route_pairs":[]}
        catalog = {"schema":"zarc.virtual-profile-catalog/1","profiles":[profile,
                   dict(profile,id="q",firmware_sha256="b"*64)],"protocols":["canfd"]}
        topology = {"schema":"zarc.reference-topology/1","id":"draft",
                    "catalog_sha256":fingerprint(catalog),
                    "ecus":[{"id":x,"profile":"p","capabilities":["io"]} for x in ("a","b")],
                    "networks":[{"id":"bus","protocol":"canfd","members":["a","b"]}],
                    "routes":[{"id":"r","source":"a","destination":"b","networks":["bus"],"gateways":[]}]}
        return TopologyEditor(topology,catalog,expected_topology_sha256=fingerprint(topology),
                              expected_catalog_sha256=fingerprint(catalog))

    def test_allocation_and_atomic_rejection(self):
        e = self.editor()
        e.allocate("a","q",["io"])
        self.assertEqual(e.graph()["nodes"][0]["firmware_sha256"],"b"*64)
        old=e.snapshot()
        with self.assertRaises(ValueError):
            e.allocate("a","missing",["io"])
        self.assertEqual(e.snapshot(),old)
        draft=e.snapshot()
        draft["networks"][0]["members"].remove("b")
        with self.assertRaises(ValueError):
            e.replace(ecus=draft["ecus"],networks=draft["networks"],routes=draft["routes"])
        self.assertEqual(e.snapshot(),old)

    def test_membership_is_atomic_and_preserves_routes(self):
        e = self.editor()
        draft = e.snapshot()
        draft["ecus"].append({"id":"c","profile":"p","capabilities":["io"]})
        draft["networks"].append({"id":"bus2","protocol":"canfd","members":["b","c"]})
        e.replace(ecus=draft["ecus"],networks=draft["networks"],routes=draft["routes"])
        old = e.snapshot()
        check = e.set_membership("bus","c",True)
        self.assertEqual(check["execution"],"NOT RUN")
        self.assertIn({"source":"ecu:c","destination":"bus:bus"},e.graph()["edges"])
        self.assertEqual(e.snapshot()["routes"],old["routes"])
        e.set_membership("bus","c",False)
        self.assertEqual(e.snapshot(),old)
        for args in (("bus","a",False),("bus","a",True),("bus","c",False),
                     ("missing","c",True),("bus","missing",True),("bus","c",1)):
            with self.assertRaises(ValueError):
                e.set_membership(*args)
            self.assertEqual(e.snapshot(),old)

if __name__ == "__main__":
    unittest.main()
