# SPDX-License-Identifier: MIT
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import load_json,write_json,sha256_file
from engineering.services.composition import resolve_service_configuration
from engineering.services.planner import create_change_plan,observe,RecordedRenodeProvider
from engineering.services.policy import gate
from engineering.services.deployment import State,stage,activate,health
from engineering.services.evidence import record,verify

def fixture(): return load_json(Path("tests/fixtures/engineering-services/composition.json"))
class CompositionTests(unittest.TestCase):
    def test_exact_budget_and_order(self):
        m=fixture();m["budgets"]={"ram_bytes":512,"flash_bytes":2048,"cpu_permille":200}
        a=resolve_service_configuration(m);self.assertEqual(a["start_order"],["sensor","body"])
        self.assertEqual(a["totals"],m["budgets"])
        self.assertEqual(a,resolve_service_configuration(copy.deepcopy(m)))
        for key in m["budgets"]:
            c=copy.deepcopy(m);c["budgets"][key]-=1
            with self.assertRaises(ValueError): resolve_service_configuration(c)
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
    def test_change_plan_keeps_mandatory_tests(self):
        graph={"sensor":[],"body":["sensor"],"build":["body"],"body-test":["build"],"base-check":[],"other":[]}
        result=create_change_plan(fixture(),["body"],graph,["base-check"])
        self.assertEqual(result["affected"],["body","build","body-test"])
        self.assertIn("base-check",result["scheduled"])
        self.assertIn("sensor",result["scheduled"])
        self.assertEqual(result["reuse_candidates"],["other"])
        self.assertEqual(result["acceptance"],"NOT RUN")
        with self.assertRaises(ValueError): create_change_plan(fixture(),["unknown"],graph,[])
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
