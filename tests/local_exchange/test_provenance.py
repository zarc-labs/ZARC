"""Candidate provenance tests using synthetic engineering facts."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.local_exchange.provenance import assess_provenance


def fixture():
    manifest = {"source_authority": "SUP-A", "revisions": ["r1", "r2"],
                "sources": [{"source_id": "SUP-A", "organization": "A", "owner": "Owner A", "revision": "s1"},
                            {"source_id": "SUP-B", "organization": "B", "owner": "Owner B", "revision": "s2"}]}
    inventories = [("one.json", {"inventory_id": "INV-1", "revision": "r1", "authority": "SUP-A",
                                  "facts": [{"fact_id": "F1", "revision": "r1", "authority": "SUP-A",
                                             "authority_kind": "source", "value": "private-value"}]}),
                   ("two.json", {"inventory_id": "INV-2", "revision": "r2", "authority": "SUP-B",
                                  "facts": [{"fact_id": "F2", "revision": "r2", "authority": "SUP-B",
                                             "authority_kind": "derived", "derived_from": ["F1"], "value": 2}]})]
    return manifest, inventories


class ProvenanceTests(unittest.TestCase):
    def test_owner_revision_and_derived_identity_preserved(self):
        report = assess_provenance(*fixture())
        self.assertEqual(report["verdict"], "PASS")
        first, second = report["records"]
        self.assertEqual((first["owner"], first["source_revision"], first["fact_revision"]), ("Owner A", "s1", "r1"))
        self.assertEqual((second["owner"], second["derived_from"], second["authority_kind"]), ("Owner B", ["F1"], "derived"))
        self.assertNotIn("private-value", str(report))
        self.assertEqual(report["source_authenticity"], "NOT VERIFIED")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def assert_refused(self, manifest, inventories, code):
        report = assess_provenance(manifest, inventories)
        self.assertEqual(report["verdict"], "FAIL")
        self.assertIn(code, {error["code"] for error in report["errors"]})
        self.assertEqual(report["records"], [])

    def test_duplicate_authority_refused_even_when_equal(self):
        manifest, inventories = fixture()
        manifest["sources"].append(dict(manifest["sources"][0]))
        self.assert_refused(manifest, inventories, "SOURCE_AUTHORITY_DUPLICATE")

    def test_missing_owner_refused(self):
        manifest, inventories = fixture()
        manifest["sources"][1]["owner"] = " "
        self.assert_refused(manifest, inventories, "SOURCE_AUTHORITY_INCOMPLETE")

    def test_unresolved_workspace_inventory_and_fact_authorities(self):
        for target, code in (("workspace", "WORKSPACE_AUTHORITY_UNRESOLVED"),
                             ("inventory", "INVENTORY_AUTHORITY_UNRESOLVED"),
                             ("fact", "FACT_AUTHORITY_UNRESOLVED")):
            manifest, inventories = fixture()
            if target == "workspace":
                manifest["source_authority"] = "unknown"
            elif target == "inventory":
                inventories[0][1]["authority"] = "unknown"
            else:
                inventories[0][1]["facts"][0]["authority"] = "unknown"
            self.assert_refused(manifest, inventories, code)

    def test_duplicate_inventory_and_fact_identity(self):
        manifest, inventories = fixture()
        inventories[1][1]["inventory_id"] = "INV-1"
        inventories[1][1]["facts"][0]["fact_id"] = "F1"
        self.assert_refused(manifest, inventories, "INVENTORY_ID_INVALID_OR_DUPLICATE")
        self.assert_refused(manifest, inventories, "FACT_ID_DUPLICATE")

    def test_missing_dependency_and_malformed_references(self):
        for refs, code in ((["missing"], "PROVENANCE_REFERENCE_UNRESOLVED"),
                           (["F1", "F1"], "PROVENANCE_REFERENCES_INVALID"),
                           ("F1", "PROVENANCE_REFERENCES_INVALID"),
                           ([], "PROVENANCE_KIND_INVALID")):
            manifest, inventories = fixture()
            inventories[1][1]["facts"][0]["derived_from"] = refs
            self.assert_refused(manifest, inventories, code)

    def test_cycle_and_self_reference_refused(self):
        manifest, inventories = fixture()
        first = inventories[0][1]["facts"][0]
        first.update(authority_kind="derived", derived_from=["F2"])
        self.assert_refused(manifest, inventories, "PROVENANCE_CYCLE_OR_DEPENDENCY")
        first["derived_from"] = ["F1"]
        self.assert_refused(manifest, inventories, "PROVENANCE_CYCLE_OR_DEPENDENCY")

    def test_revision_and_source_kind_refused(self):
        manifest, inventories = fixture()
        first = inventories[0][1]["facts"][0]
        first["revision"] = "r2"
        first["derived_from"] = ["F2"]
        self.assert_refused(manifest, inventories, "FACT_PROVENANCE_REVISION_INVALID")
        self.assert_refused(manifest, inventories, "PROVENANCE_KIND_INVALID")

    def test_long_chain_and_order_independence(self):
        manifest, inventories = fixture()
        facts = inventories[1][1]["facts"]
        for i in range(3, 1500):
            facts.append({"fact_id": f"F{i}", "revision": "r2", "authority": "SUP-B",
                          "authority_kind": "derived", "derived_from": [f"F{i-1}"]})
        first = assess_provenance(manifest, inventories)
        self.assertEqual(first["verdict"], "PASS")
        facts.reverse()
        inventories.reverse()
        self.assertEqual(first, assess_provenance(manifest, inventories))

if __name__ == "__main__":
    unittest.main()
