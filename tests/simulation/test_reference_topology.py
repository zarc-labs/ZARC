# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from engineering.simulation.reference_topology import fingerprint, validate_reference_topology


class ReferenceTopologyTests(unittest.TestCase):
    def setUp(self):
        def profile(name, provider, processor, os, capabilities, protocols, pairs):
            return dict(id=name, provider=provider, processor=processor, os=os, target=name,
                        firmware_sha256="a" * 64, capabilities=capabilities,
                        protocols=protocols, route_pairs=pairs)
        self.catalog = dict(schema="zarc.virtual-profile-catalog/1", protocols=["canfd", "ethernet"],
                            profiles=[profile("sensor", "renode", "arm-m", "zephyr", ["gpio"], ["canfd"], []),
                                      profile("bridge", "renode", "arm-m", "zephyr", ["gateway"],
                                              ["canfd", "ethernet"], [["canfd", "ethernet"]]),
                                      profile("compute", "qemu", "arm-a", "linux", ["observe"], ["ethernet"], [])])
        self.topology = dict(schema="zarc.reference-topology/1", id="fixture", catalog_sha256=fingerprint(self.catalog),
                             ecus=[dict(id="s", profile="sensor", capabilities=["gpio"]),
                                   dict(id="g", profile="bridge", capabilities=["gateway"]),
                                   dict(id="c", profile="compute", capabilities=["observe"])],
                             networks=[dict(id="bus", protocol="canfd", members=["s", "g"]),
                                       dict(id="backbone", protocol="ethernet", members=["g", "c"])],
                             routes=[dict(id="read", source="s", destination="c", networks=["bus", "backbone"],
                                          gateways=["g"])])

    def check(self):
        return validate_reference_topology(self.topology, self.catalog,
                    expected_topology_sha256=fingerprint(self.topology),
                    expected_catalog_sha256=fingerprint(self.catalog))

    def test_heterogeneous_topology_and_no_execution_claim(self):
        original = copy.deepcopy((self.topology, self.catalog))
        report = self.check()
        self.assertEqual((report["ecu_count"], report["network_count"], report["provider_count"]), (3, 2, 2))
        self.assertEqual(report["route_count"], 1)
        self.assertEqual(report["configuration_check"], "PASS")
        self.assertEqual(report["execution"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual((self.topology, self.catalog), original)
        self.assertEqual(report, self.check())

    def test_pins_are_required(self):
        with self.assertRaisesRegex(ValueError, "topology identity mismatch"):
            validate_reference_topology(self.topology, self.catalog, expected_topology_sha256="0"*64,
                                        expected_catalog_sha256=fingerprint(self.catalog))
        self.catalog["profiles"][0]["firmware_sha256"] = "b"*64
        with self.assertRaisesRegex(ValueError, "catalog identity mismatch"):
            self.check()

    def test_unknown_profile_and_capability(self):
        for field, value in (("profile", "missing"), ("capabilities", ["unsupported"])):
            with self.subTest(field=field):
                original = self.topology["ecus"][0][field]
                self.topology["ecus"][0][field] = value
                with self.assertRaises(ValueError):
                    self.check()
                self.topology["ecus"][0][field] = original

    def test_unsupported_network_membership(self):
        self.topology["networks"][1]["members"].append("s")
        with self.assertRaisesRegex(ValueError, "lacks network protocol"):
            self.check()

    def test_reverse_route_is_not_implicit(self):
        self.topology["routes"][0].update(source="c", destination="s", networks=["backbone", "bus"])
        with self.assertRaisesRegex(ValueError, "directed protocol route"):
            self.check()

    def test_missing_gateway_attachment(self):
        self.topology["routes"][0]["gateways"] = []
        with self.assertRaisesRegex(ValueError, "gateway chain"):
            self.check()

    def test_duplicate_network_refused(self):
        self.topology["networks"].append(copy.deepcopy(self.topology["networks"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate inventory"):
            self.check()

    def test_unknown_fields_refused(self):
        self.topology["ecus"][0]["execution"] = "PASS"
        with self.assertRaisesRegex(ValueError, "invalid record fields"):
            self.check()

    def test_malformed_identity_refused(self):
        self.topology["routes"][0]["source"] = []
        with self.assertRaisesRegex(ValueError, "invalid route endpoints"):
            self.check()

    def test_gateway_must_have_allocated_capability(self):
        bridge = self.catalog["profiles"][1]
        bridge["capabilities"].append("observe")
        self.topology["catalog_sha256"] = fingerprint(self.catalog)
        self.topology["ecus"][1]["capabilities"] = ["observe"]
        with self.assertRaisesRegex(ValueError, "gateway capability"):
            self.check()

    def test_unknown_network_and_unattached_ecu_refused(self):
        self.topology["routes"][0]["networks"] = ["bus", "unknown"]
        with self.assertRaisesRegex(ValueError, "unknown route network"):
            self.check()
        self.topology["routes"][0]["networks"] = ["bus", "backbone"]
        self.topology["ecus"].append(dict(id="unused", profile="compute", capabilities=["observe"]))
        with self.assertRaisesRegex(ValueError, "without allocated network"):
            self.check()

    def test_direct_same_network_route(self):
        self.topology["routes"].append(dict(id="direct", source="s", destination="g",
                                            networks=["bus"], gateways=[]))
        self.assertEqual(self.check()["route_count"], 2)

if __name__ == "__main__":
    unittest.main()
