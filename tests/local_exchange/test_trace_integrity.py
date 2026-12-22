"""Synthetic structural trace integrity checks; no product acceptance."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest
from engineering.local_exchange.trace_integrity import assess_trace_integrity


class Workspace:
    workspace_id = "WS-TEST"
    configuration_id = "CFG-TEST"
    profiles = ["H0"]
    manifest = {"requirement_set": "requirements-v3.0.0"}

    def __init__(self):
        self.data = {
            "needs": {"needs": [{"need_id": "N"}]},
            "requirements": {"requirements": [{"requirement_id": "R", "need_ids": ["N"],
                "design_ids": ["D"], "verification_ids": ["V"], "owner": "Owner",
                "configuration_id": "CFG-TEST", "profile": "H0"}]},
            "design": {"designs": [{"design_id": "D", "requirement_ids": ["R"]}]},
            "verification": {"verifications": [{"verification_id": "V", "requirement_ids": ["R"],
                "evidence_ids": ["E"], "configuration_id": "CFG-TEST"}]},
            "evidence": {"evidence": [{"evidence_id": "E", "verification_ids": ["V"],
                "configuration_id": "CFG-TEST", "scope": {"configuration_id": "CFG-TEST", "requirement_ids": ["R"]},
                "result_state": "PASS"}]},
            "conformance": {"configuration_id": "CFG-TEST", "profiles": ["H0"],
                "requirement_set": "requirements-v3.0.0", "evidence_ids": []},
        }

    def role(self, name):
        return [(name + ".json", self.data[name])] if name in self.data else []


class TraceIntegrityTests(unittest.TestCase):
    def codes(self, ws):
        return {row["code"] for row in assess_trace_integrity(ws)}

    def test_valid_graph_and_no_mutation(self):
        ws = Workspace()
        original = deepcopy(ws.data)
        self.assertEqual(assess_trace_integrity(ws), [])
        self.assertEqual(ws.data, original)

    def test_missing_reverse_edges(self):
        for role, field, key in (("design", "designs", "requirement_ids"),
                                 ("verification", "verifications", "requirement_ids"),
                                 ("evidence", "evidence", "verification_ids")):
            with self.subTest(role=role):
                ws = Workspace()
                ws.data[role][field][0][key] = []
                self.assertIn("TRACE_REVERSE_MISSING", self.codes(ws))

    def test_missing_forward_edges(self):
        for role, field, key in (("requirements", "requirements", "design_ids"),
                                 ("requirements", "requirements", "verification_ids"),
                                 ("verification", "verifications", "evidence_ids")):
            with self.subTest(key=key):
                ws = Workspace()
                ws.data[role][field][0][key] = []
                self.assertIn("TRACE_REVERSE_MISSING", self.codes(ws))

    def test_duplicate_identity_and_orphan_need(self):
        ws = Workspace()
        ws.data["design"]["designs"].append(deepcopy(ws.data["design"]["designs"][0]))
        ws.data["needs"]["needs"].append({"need_id": "unused"})
        self.assertIn("TRACE_DUPLICATE_ID", self.codes(ws))
        self.assertIn("TRACE_ORPHAN", self.codes(ws))

    def test_missing_targets_and_owner(self):
        ws = Workspace()
        row = ws.data["requirements"]["requirements"][0]
        row.update(need_ids=["unknown"], owner=" ")
        self.assertIn("TRACE_TARGET_MISSING", self.codes(ws))
        self.assertIn("TRACE_OWNER_MISSING", self.codes(ws))

    def test_scope_and_configuration(self):
        ws = Workspace()
        row = ws.data["evidence"]["evidence"][0]
        row["scope"] = {"configuration_id": "other", "requirement_ids": ["other"]}
        self.assertIn("TRACE_EVIDENCE_SCOPE", self.codes(ws))
        self.assertIn("TRACE_CONFIGURATION", self.codes(ws))

    def test_profile_and_declaration_revision(self):
        ws = Workspace()
        ws.data["conformance"]["requirement_set"] = "other"
        ws.data["requirements"]["requirements"][0]["profile"] = "other"
        self.assertIn("TRACE_PROFILE", self.codes(ws))
        self.assertIn("TRACE_DECLARATION_SCOPE", self.codes(ws))
        del ws.data["conformance"]
        self.assertIn("TRACE_DECLARATION_CARDINALITY", self.codes(ws))

    def test_missing_evidence_allowed_as_incomplete_graph(self):
        ws = Workspace()
        ws.data["verification"]["verifications"][0]["evidence_ids"] = []
        ws.data["evidence"]["evidence"] = []
        self.assertEqual(assess_trace_integrity(ws), [])

    def test_nonpassing_evidence_not_structural_error(self):
        ws = Workspace()
        ws.data["evidence"]["evidence"][0]["result_state"] = "PARTIAL"
        self.assertEqual(assess_trace_integrity(ws), [])

if __name__ == "__main__":
    unittest.main()
