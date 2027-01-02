# SPDX-License-Identifier: Apache-2.0
"""Offline project and numerical interchange regressions using fictional specimens."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.local_exchange.serialization import sha256_object
from engineering.integration.virtual_engineering_project import (
    PROJECT, EXPERIMENT, OAIF_EDITION, ProjectError, compare_experiments, compare_projects,
    export_experiment, export_project, import_experiment, import_project,
    provider_catalog, resolve_scenario, validate_experiment, validate_project,
)


def ratio(n, d=1):
    return {"numerator": str(n), "denominator": str(d)}


class VirtualEngineeringProjectTests(unittest.TestCase):
    def setUp(self):
        self.project = {"format": PROJECT, "oaifEdition": OAIF_EDITION, "id": "Specimen",
                        "name": "Fictional measurement comparison", "sourceRevision": "0" * 40,
                        "providers": [{"id": p, "technology": p, "version": "example",
                                       "artifactFormats": ["oaif.measurement-document/1"],
                                       "fidelity": "synthetic", "timingSemantics": "logical",
                                       "limitations": ["No external execution verified"]}
                                      for p in ("AAOS", "Linux", "Zephyr", "QEMU")],
                        "components": [{"id": p + "Specimen", "name": p + " specimen",
                                        "version": "example", "provider": p}
                                       for p in ("AAOS", "Linux", "Zephyr", "QEMU")],
                        "relationships": [{"id": "comparison", "source": "LinuxSpecimen",
                                           "target": "ZephyrSpecimen", "description": "Compare specimens"}],
                        "parameters": [{"id": "length", "unit": "metre", "default": ratio(1)},
                                       {"id": "count", "unit": "one", "default": ratio(3)}],
                        "variants": [{"id": "base", "components": ["LinuxSpecimen", "ZephyrSpecimen"],
                                      "overrides": {"length": ratio(3, 2)}}],
                        "scenarios": [{"id": "sample", "name": "Sample", "variant": "base",
                                       "description": "Fictional lengths", "seed": 42}]}
        self.data = json.loads((Path(__file__).parent / "fixtures" / "oaif7" /
                                "cross-document-series.example.json").read_text(encoding="utf-8"))
        self.schemas = {name: json.loads(SCHEMA_BYTES[name])
                        for name in ("measurement-document", "semantic-library", "timing")}

    def experiment(self, prefix, component):
        return {"format": EXPERIMENT, "oaifEdition": OAIF_EDITION, "id": prefix,
                "projectDigest": sha256_object(self.project), "scenario": "sample", "component": component,
                "mode": "synthetic", "tool": "fixture", "toolVersion": "1", "outcome": "complete",
                "reason": None, "document": self.data[prefix + "Document"],
                "selection": self.data[prefix + "Ids"]}

    def test_project_round_trip_and_resolve(self):
        before = deepcopy(self.project)
        encoded = export_project(self.project)
        self.assertEqual(import_project(encoded), before)
        self.assertEqual(export_project(import_project(encoded)), encoded)
        self.assertEqual(resolve_scenario(self.project, "sample")["parameters"],
                         [{"id": "length", "unit": "metre", "value": ratio(3, 2)},
                          {"id": "count", "unit": "one", "value": ratio(3)}])
        self.assertEqual(self.project, before)

    def test_provider_catalog_does_not_infer_execution(self):
        for provider in provider_catalog(self.project):
            self.assertEqual(provider["capabilityState"], "declared")
            self.assertEqual(provider["verifiedArtifactFormats"], [])
            self.assertEqual(provider["externalQualification"], "NOT RUN")

    def test_catalogue_platforms_can_be_declared_in_projects(self):
        from engineering.integration.virtual_engineering_technology import technology_coverage
        labels = [r["technology"] for r in technology_coverage()["entries"] if r["group"] == "platform"]
        labels += ["ThreadX", "Xen"]
        for label in labels:
            with self.subTest(label=label):
                project = deepcopy(self.project)
                project["providers"][0]["technology"] = label
                self.assertEqual(import_project(export_project(project)), project)
                provider = provider_catalog(project)[0]
                self.assertEqual(provider["technology"], label)
                self.assertEqual(provider["availability"], "not-assessed")
                self.assertEqual(provider["externalQualification"], "NOT RUN")

    def test_project_change_reports_order_and_identity(self):
        after = deepcopy(self.project)
        after["parameters"].reverse()
        after["variants"][0]["overrides"]["length"] = ratio(2)
        report = compare_projects(self.project, after)
        self.assertEqual(report["sections"]["variants"]["changed"], ["base"])
        self.assertEqual(report["sections"]["parameters"]["changed"], [])
        self.assertTrue(report["sections"]["parameters"]["orderChanged"])
        self.assertNotEqual(report["beforeDigest"], report["afterDigest"])
        self.assertEqual(report["evidenceApplicability"], "NOT ASSESSED")

    def test_refusals(self):
        for edit in (lambda p: p.update(oaifEdition="6.0.0"),
                     lambda p: p.update(format="zarc.virtual-engineering-project/2"),
                     lambda p: p["providers"].append(p["providers"][0]),
                     lambda p: p["components"][0].update(provider="unknown"),
                     lambda p: p["relationships"][0].update(target="unknown"),
                     lambda p: p["variants"][0]["overrides"].update(unknown=ratio(1)),
                     lambda p: p["scenarios"][0].update(seed=True),
                     lambda p: p["scenarios"][0].update(variant="unknown")):
            with self.subTest(edit=edit):
                invalid = deepcopy(self.project)
                edit(invalid)
                with self.assertRaises(ProjectError):
                    validate_project(invalid)
        with self.assertRaises(ProjectError):
            import_project(b'{"format":"a","format":"b"}')

    def test_experiment_round_trip_and_comparison(self):
        left, right = self.experiment("reference", "LinuxSpecimen"), self.experiment("candidate", "ZephyrSpecimen")
        original = deepcopy(left)
        data = export_experiment(self.project, left, self.schemas)
        self.assertEqual(import_experiment(self.project, data, self.schemas), original)
        result = compare_experiments(self.project, left, right, self.data["mapping"], self.schemas)
        self.assertEqual(result["referenceMode"], "synthetic")
        self.assertEqual(result["externalQualification"], "NOT RUN")
        self.assertEqual(result["comparison"]["rows"][1]["delta"], ratio(1, 10))
        self.assertEqual(result["comparison"]["counts"]["compared"], 2)
        self.assertEqual(result["comparison"]["counts"]["candidateUnavailable"], 1)
        self.assertEqual(left, original)

    def test_failed_outcome_and_identity_refusal(self):
        left = self.experiment("reference", "LinuxSpecimen")
        for edit in (lambda r: r.update(projectDigest="a" * 64),
                     lambda r: r.update(component="AAOSSpecimen"),
                     lambda r: r.update(selection=["missing"]),
                     lambda r: r.update(outcome="failed", reason="unavailable"),
                     lambda r: r.update(mode="verified")):
            invalid = deepcopy(left)
            edit(invalid)
            with self.assertRaises(ProjectError):
                validate_experiment(self.project, invalid, self.schemas)
        failed = dict(left, outcome="not-run", reason="Tool unavailable", document=None, selection=[])
        self.assertEqual(validate_experiment(self.project, failed, self.schemas), failed)
        with self.assertRaises(ProjectError):
            compare_experiments(self.project, failed, left, self.data["mapping"], self.schemas)


if __name__ == "__main__":
    unittest.main()
