# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from engineering.services.composition import resolve_service_configuration
from engineering.services.service_registry import publish_service_registry


class ServiceRegistryTests(unittest.TestCase):
    def setUp(self):
        def service(sid, dependencies):
            return dict(id=sid, version="1", selected=True, mandatory=True, requires=["native"],
                        dependencies=dependencies, resources=[sid],
                        allocation=dict(ram_bytes=10,flash_bytes=10,cpu_permille=10))
        self.manifest=dict(schema="zarc.service-composition/1",target="fixture",
            environment="SYNTHETIC_HOST",execution_mode="isolated-host",capabilities={"native":True},
            budgets=dict(ram_bytes=100,flash_bytes=100,cpu_permille=100),
            services=[service("sink",["source"]),service("source",[])])
        self.catalog={"schema":"zarc.service-catalog/1","services":{}}
        for item in self.manifest["services"]:
            self.catalog["services"][item["id"]]=dict(
                {k:copy.deepcopy(item[k]) for k in ("version","dependencies","mandatory","allocation")},
                access="LOCAL_ONLY",readiness_ref="ready-fixture",
                lifecycle={k:dict(deadline_ticks=10,policy_ref="policy-fixture")
                           for k in ("start","stop","pause","resume")})
        self.observation=dict(manifest_sha256=resolve_service_configuration(self.manifest)["manifest_sha256"],
                              services={"source":"READY","sink":"READY"})

    def test_exact_registry_and_order(self):
        before=copy.deepcopy((self.manifest,self.catalog,self.observation))
        result=publish_service_registry(self.manifest,self.catalog,self.observation)
        self.assertEqual([x["id"] for x in result["services"]],["source","sink"])
        self.assertTrue(result["mandatory_services_reported_ready"])
        self.assertEqual(result["native_readiness"],"NOT ASSESSED")
        self.assertEqual(result["acceptance"],"NOT RUN")
        self.assertEqual(before,(self.manifest,self.catalog,self.observation))

    def test_unavailable_stopped_and_degraded_distinct(self):
        for state in ("UNAVAILABLE","STOPPED","DEGRADED"):
            self.observation["services"]["source"]=state
            result=publish_service_registry(self.manifest,self.catalog,self.observation)
            self.assertEqual(result["services"][0]["observed_state"],state)
            self.assertFalse(result["services"][1]["ready"])
            self.assertFalse(result["mandatory_services_reported_ready"])
        self.assertFalse(publish_service_registry(self.manifest,self.catalog)["mandatory_services_reported_ready"])

    def test_transitive_readiness(self):
        leaf=copy.deepcopy(self.manifest["services"][0])
        leaf.update(id="leaf",dependencies=["sink"],resources=["leaf"])
        self.manifest["services"].append(leaf)
        descriptor=copy.deepcopy(self.catalog["services"]["sink"])
        descriptor["dependencies"]=["sink"]
        self.catalog["services"]["leaf"]=descriptor
        self.observation["manifest_sha256"]=resolve_service_configuration(self.manifest)["manifest_sha256"]
        self.observation["services"].update(source="DEGRADED",sink="READY",leaf="READY")
        result=publish_service_registry(self.manifest,self.catalog,self.observation)
        self.assertFalse(result["services"][-1]["ready"])

    def test_missing_and_mismatched_catalog(self):
        source=self.catalog["services"].pop("source")
        with self.assertRaises(ValueError):
            publish_service_registry(self.manifest,self.catalog)
        self.catalog["services"]["source"]=source
        source["allocation"]["ram_bytes"]=11
        with self.assertRaises(ValueError):
            publish_service_registry(self.manifest,self.catalog)

    def test_lifecycle_and_access(self):
        source=self.catalog["services"]["source"]
        source["lifecycle"]["pause"]["deadline_ticks"]=0
        with self.assertRaises(ValueError):
            publish_service_registry(self.manifest,self.catalog)
        source["lifecycle"]["pause"]["deadline_ticks"]=10
        source["access"]="RAW_HARDWARE"
        with self.assertRaises(ValueError):
            publish_service_registry(self.manifest,self.catalog)

    def test_observation_identity_and_unknown_service(self):
        self.observation["services"]["extra"]="READY"
        with self.assertRaises(ValueError):
            publish_service_registry(self.manifest,self.catalog,self.observation)
        self.observation["services"].pop("extra")
        self.observation["manifest_sha256"]="0"*64
        with self.assertRaises(ValueError):
            publish_service_registry(self.manifest,self.catalog,self.observation)

if __name__ == "__main__":
    unittest.main()
