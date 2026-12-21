# SPDX-License-Identifier: Apache-2.0
import copy
import shutil
import unittest
from hashlib import sha256
from engineering.simulation.reference_host_campaign import (SOURCE, compiled_role_inventory,
                                                            declare_reference_packs,
                    run_host_campaign, validate_reference_packs)
from engineering.simulation.reference_topology import fingerprint


class ReferencePackTests(unittest.TestCase):
    """ZARC-ADOPT-074: declared domain reference packs against the same core."""

    def refuse(self, mutate):
        document = declare_reference_packs()
        mutate(document)
        with self.assertRaises(ValueError):
            validate_reference_packs(document)

    def test_packs_share_one_core_and_partition_the_inventory(self):
        document = declare_reference_packs()
        self.assertEqual([pack["pack"] for pack in document["packs"]],
                         ["body", "sensor", "thermal_supervision"])
        roles = compiled_role_inventory()
        self.assertEqual(len(roles), 21)
        covered = [role for pack in document["packs"] for role in pack["roles"]]
        self.assertEqual(len(covered), len(set(covered)))
        self.assertEqual(sorted(set(covered) | set(document["unallocated_roles"])), roles)
        self.assertEqual(document["core"]["source_sha256"], sha256(SOURCE.read_bytes()).hexdigest())
        self.assertTrue(document["core"]["shared_by_all_packs"])
        self.assertEqual(document["acceptance"], "NOT RUN")

    def test_each_pack_documents_dependencies_and_scope_exclusions(self):
        document = declare_reference_packs()
        for pack in document["packs"]:
            self.assertTrue(pack["domain_dependencies"])
            self.assertEqual(pack["product_algorithms"], "compiled-role-functions")
            for name, value in pack["scope_exclusions"].items():
                self.assertIn(value, ("NOT DECLARED", "NOT ASSERTED", "NOT RUN"))
        result = validate_reference_packs(document)
        self.assertEqual(result["validation"], "VALID")
        self.assertEqual(result["packs"], 3)
        self.assertEqual(result["common_runtime_build"], "NOT RUN")
        self.assertEqual(result["independent_verification"], "NOT RUN")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_packs_refuse_core_inventory_and_overclaim(self):
        self.refuse(lambda doc: doc["packs"][0]["roles"].append("ghost"))
        self.refuse(lambda doc: doc["packs"][0]["roles"].append("sensor"))
        self.refuse(lambda doc: doc["core"].update(source_sha256="f" * 64))
        self.refuse(lambda doc: doc["core"].update(shared_by_all_packs=False))
        self.refuse(lambda doc: doc["packs"][1]["scope_exclusions"].update(calibration="APPROVED"))
        self.refuse(lambda doc: doc["packs"][1]["scope_exclusions"].update(safety_assumptions="ASSERTED"))
        self.refuse(lambda doc: doc["packs"][2]["scope_exclusions"].pop("physical_execution"))
        self.refuse(lambda doc: doc.update(unallocated_roles=[]))
        self.refuse(lambda doc: doc.update(schema="zarc.domain-reference-packs/2"))


@unittest.skipUnless(shutil.which("cc"), "host C compiler unavailable")
class ReferenceHostTests(unittest.TestCase):
    def test_compiled_host_roles_match_reference(self):
        result = run_host_campaign()
        record = result["record"]
        self.assertEqual(record["comparison"], "MATCH")
        self.assertEqual(record["host_execution"], "COMPLETED")
        self.assertEqual(record["compared_frames"], 24)
        self.assertEqual(record["executed_role_steps"], 504)
        self.assertEqual(record["host_graph"]["record"]["configuration"]["ecu_count"], 21)
        for key in ("target_emulator_execution", "wire_execution", "physical_correlation", "acceptance"):
            self.assertEqual(record[key], "NOT RUN")
        self.assertEqual(result["record_sha256"], fingerprint(record))

if __name__ == "__main__":
    unittest.main()
