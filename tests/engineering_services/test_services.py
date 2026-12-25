# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import load_json,write_json,sha256_file
from engineering.services.composition import resolve_service_configuration, review_component_placements, CompositionRejection
from engineering.services.planner import create_change_plan
from engineering.simulation.renode_provider import observe, RecordedRenodeProvider
from engineering.services.policy import gate
from engineering.services.deployment import State,stage,activate,health
from engineering.services.evidence import record,verify

def fixture(): return load_json(Path(__file__).resolve().parents[2] / "tests/fixtures/engineering-services/composition.json")
class CompositionTests(unittest.TestCase):
    def test_exact_budget_and_order(self):
        m=fixture();m["budgets"]={"ram_bytes":512,"flash_bytes":2048,"cpu_permille":200}
        a=resolve_service_configuration(m);self.assertEqual(a["start_order"],["sensor","body"])
        self.assertEqual(a["totals"],m["budgets"])
        self.assertEqual(a,resolve_service_configuration(copy.deepcopy(m)))
        for key in m["budgets"]:
            c=copy.deepcopy(m);c["budgets"][key]-=1
            with self.assertRaises(ValueError): resolve_service_configuration(c)
    def test_resolved_budget_is_detached_from_manifest(self):
        manifest = fixture()
        expected = copy.deepcopy(manifest)
        resolved = resolve_service_configuration(manifest)
        original_digest = resolved["manifest_sha256"]
        manifest["budgets"]["ram_bytes"] = 0
        self.assertEqual(resolved["budgets"], expected["budgets"])
        self.assertEqual(resolved["manifest_sha256"], original_digest)
        resolved["budgets"]["flash_bytes"] = 0
        self.assertEqual(manifest["budgets"]["flash_bytes"],
                         expected["budgets"]["flash_bytes"])
        self.assertEqual(resolve_service_configuration(expected)["manifest_sha256"],
                         original_digest)

    def test_obsolete_configuration_schema_is_rejected(self):
        manifest = fixture()
        manifest["schema"] = "zarc.alpha-composition/1"
        with self.assertRaises(ValueError):
            resolve_service_configuration(manifest)

    def test_invalid_fixtures(self):
        for mutation in (lambda m:m["services"][0]["dependencies"].append("body"),
                         lambda m:m["services"][0]["dependencies"].append("missing"),
                         lambda m:m["services"][0].update(selected=False),
                         lambda m:m["services"][1]["resources"].append("bench-input"),
                         lambda m:m["services"][1]["requires"].append("missing"),
                         lambda m:m["services"][1]["requires"].append("physical"),
                         lambda m:m["services"][0]["allocation"].update(ram_bytes=True),
                         lambda m:m.update(execution_mode="isolated-host")):
            m=fixture();mutation(m)
            with self.assertRaises(ValueError): resolve_service_configuration(m)
    def test_placement_review_reports_constraints_and_preserves_baseline(self):
        manifest = fixture()
        original = copy.deepcopy(manifest)
        service = copy.deepcopy(manifest["services"][1])
        service.update(id="extra", mandatory=False, resources=["bench-extra"])
        def proposal(name, **changes):
            return {"proposal_id": name, "service": {**copy.deepcopy(service), **changes}}
        proposals = [
            proposal("valid"),
            proposal("denied", id="not-authorized"),
            proposal("conflict", resources=["bench-input"]),
            proposal("dependency", dependencies=["absent"]),
            proposal("unavailable-feature", requires=["physical"]),
            proposal("budget", allocation={"ram_bytes": 513, "flash_bytes": 0, "cpu_permille": 0}),
            proposal("policy", id="body", mandatory=False),
            proposal("invalid-selection", selected=False),
            proposal("valid-again"),
        ]
        proposals_before = copy.deepcopy(proposals)
        report = review_component_placements(manifest, proposals, authorized_components=["extra", "body"])
        decisions = {p["proposal_id"]: p for p in report["placements"]}
        self.assertEqual(report["admitted_configuration"], resolve_service_configuration(original))
        self.assertEqual(manifest, original)
        self.assertEqual(proposals, proposals_before)
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        expected = {"denied": "declared_authority.component_ids",
                    "conflict": "resources.bench-input",
                    "dependency": "services.extra.dependencies",
                    "unavailable-feature": "manifest.capabilities.physical",
                    "budget": "manifest.budgets.ram_bytes",
                    "policy": "services.body.mandatory",
                    "invalid-selection": "proposal.service.selected"}
        for name, constraint in expected.items():
            with self.subTest(name=name):
                self.assertEqual(decisions[name]["decision"], "REJECTED")
                self.assertEqual(decisions[name]["source_constraint"], constraint)
                self.assertTrue(decisions[name]["reason"])
                self.assertNotIn("resolved_configuration", decisions[name])
        for name in ("valid", "valid-again"):
            self.assertEqual(decisions[name]["decision"], "VALID_CANDIDATE")
            self.assertIn("extra", decisions[name]["resolved_configuration"]["start_order"])
        self.assertEqual(decisions["valid"]["resolved_configuration"], decisions["valid-again"]["resolved_configuration"])
        self.assertNotIn("extra", report["admitted_configuration"]["start_order"])

    def test_placement_review_rejects_malformed_and_ambiguous_inventory(self):
        manifest = fixture()
        proposal = {"proposal_id": "missing-service"}
        report = review_component_placements(manifest, [proposal], authorized_components=[])
        self.assertEqual(report["placements"][0]["source_constraint"], "proposal")
        with self.assertRaises(ValueError):
            review_component_placements(manifest, [proposal, proposal], authorized_components=[])
        with self.assertRaises(ValueError):
            review_component_placements(manifest, [proposal], authorized_components=["body", "body"])
        manifest["budgets"]["ram_bytes"] = 0
        with self.assertRaises(CompositionRejection) as context:
            review_component_placements(manifest, [proposal], authorized_components=[])
        self.assertEqual(context.exception.source_constraint, "manifest.budgets.ram_bytes")

    def test_change_plan_keeps_mandatory_tests(self):
        graph={"sensor":[],"body":["sensor"],"build":["body"],"body-test":["build"],"base-check":[],"other":[]}
        result=create_change_plan(fixture(),["body"],graph,["base-check"])
        self.assertEqual(result["affected"],["body","build","body-test"])
        self.assertIn("base-check",result["scheduled"])
        self.assertIn("sensor",result["scheduled"])
        self.assertEqual(result["reuse_candidates"],["other"])
        self.assertEqual(result["acceptance"],"NOT RUN")
        with self.assertRaises(ValueError): create_change_plan(fixture(),["unknown"],graph,[])
    def test_change_plan_rejects_malformed_inputs(self):
        for graph, changes, mandatory in (
            ({1: []}, ["body"], []),
            ({"body": "sensor"}, ["body"], []),
            ({"body": [1]}, ["body"], []),
            ({"body": []}, "body", []),
            ({"body": []}, [[]], []),
            ({"body": []}, ["body"], [None]),
        ):
            with self.subTest(graph=graph, changes=changes, mandatory=mandatory):
                with self.assertRaises(ValueError):
                    create_change_plan(fixture(), changes, graph, mandatory)

    def test_provider_rejects_unsupported(self):
        with self.assertRaises(ValueError): observe(RecordedRenodeProvider(),"unknown","baseline",Path("."))
class PolicyTests(unittest.TestCase):
    def test_no_authority(self):
        proposal={"model_id":"m1","model_sha256":"a"*64,"input_sha256":"b"*64,"kind":"recommend-test",
                  "created_ms":10,"expires_ms":20,"confidence_permille":900,"domain":"bench","target":"body","proposed_value":"repeat"}
        registry={"m1":{"digest":"a"*64,"domain":"bench"}}
        result=gate(proposal,registry,now_ms=15,authorized=True)
        self.assertEqual(result["decision"],"REVIEW_CANDIDATE")
        self.assertFalse(result["execution_authority"])
        for change in ({"kind":"actuate"},{"confidence_permille":100},{"expires_ms":14},{"model_sha256":"c"*64}):
            self.assertEqual(gate({**proposal,**change},registry,now_ms=15,authorized=True)["decision"],"REJECT")
        for authorization in (False, None, 1, "false", "true", [], {"allowed": True}):
            with self.subTest(authorization=authorization):
                decision=gate(proposal,registry,now_ms=15,authorized=authorization)
                self.assertEqual(decision["decision"],"REJECT")
                self.assertIn("UNAUTHORIZED",decision["reasons"])
    def test_validity_window_is_half_open(self):
        proposal={"model_id":"m1","model_sha256":"a"*64,"input_sha256":"b"*64,"kind":"recommend-test",
                  "created_ms":10,"expires_ms":20,"confidence_permille":900,"domain":"bench","target":"body","proposed_value":"repeat"}
        registry={"m1":{"digest":"a"*64,"domain":"bench"}}
        self.assertEqual(gate(proposal,registry,now_ms=19,authorized=True)["decision"],"REVIEW_CANDIDATE")
        for now in (20,21):
            decision=gate(proposal,registry,now_ms=now,authorized=True)
            self.assertEqual(decision["decision"],"REJECT")
            self.assertIn("STALE_OR_FUTURE",decision["reasons"])
class DeploymentTests(unittest.TestCase):
    def test_stage_health_recovery(self):
        original=State("a"*64,1)
        for kwargs in ({"signature_verified":False},{"compatible":False},{"maintenance_authorized":False}):
            flags={"signature_verified":True,"compatible":True,"maintenance_authorized":True};flags.update(kwargs)
            with self.assertRaises(ValueError): stage(original,"b"*64,2,**flags)
        flags=dict(signature_verified=True,compatible=True,maintenance_authorized=True)
        with self.assertRaises(ValueError): stage(original,"b"*64,1,**flags)
        s=stage(original,"b"*64,2,**flags)
        with self.assertRaises(ValueError): activate(s,"c"*64)
        a=activate(s,"b"*64);self.assertEqual(a.active_digest,"a"*64)
        self.assertEqual(health(a,healthy=True,observed_digest="b"*64),State("b"*64,2))
        self.assertEqual(health(a,healthy=False,observed_digest="b"*64,recovery_digest="a"*64),original)
        self.assertEqual(health(a,healthy=False,observed_digest="b"*64).phase,"RECOVERY_BLOCKED")
class EvidenceTests(unittest.TestCase):
    def test_invalid_configuration_type_is_refused(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "raw.txt").write_text("fixture", encoding="utf-8")
            for value in (None, [], "configuration", 1):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    record(root, identity="case1", configuration=value,
                           observations=["raw.txt"], source_commit="a"*40,
                           environment="SYNTHETIC_HOST", state="PASS")

    def test_integrity_does_not_change_source_verdict(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"raw.txt").write_text("failed fixture")
            data=record(root,identity="case1",configuration=resolve_service_configuration(fixture()),observations=["raw.txt"],
                        source_commit="a"*40,environment="SYNTHETIC_HOST",state="FAIL")
            write_json(root/"record.json",data);digest=sha256_file(root/"record.json")
            verdict=verify(root,digest);self.assertEqual(verdict["integrity"],"PASS")
            self.assertEqual(verdict["source_result"],"FAIL")
            self.assertEqual(verdict["acceptance"],"NOT RUN")
            (root/"raw.txt").write_text("altered")
            with self.assertRaises(ValueError): verify(root,digest)

if __name__ == "__main__":
    unittest.main()
