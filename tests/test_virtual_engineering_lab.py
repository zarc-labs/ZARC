# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
from pathlib import Path
import unittest

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.local_exchange.serialization import canonical_bytes
from engineering.local_exchange.virtual_engineering_project import ProjectError
from engineering.local_exchange.virtual_engineering_lab import (
    compatibility_catalog, create_lab_bundle, export_lab_bundle, import_lab_bundle,
    export_measurement_table, import_measurement_table, reference_lab, plan_parameter_sweep,
    convert_experiment_unit,
)


def ratio(n, d=1):
    return {"numerator": str(n), "denominator": str(d)}


class ReferenceLabTests(unittest.TestCase):
    def setUp(self):
        self.schemas = {k: json.loads(SCHEMA_BYTES[k]) for k in
                        ("measurement-document", "semantic-library", "timing")}
        self.bundle = reference_lab("a" * 40, self.schemas)

    def test_reference_lab_independent_arithmetic(self):
        a, b = [x["document"]["measurements"] for x in self.bundle["experiments"][:2]]
        self.assertEqual([x["canonicalValue"] for x in a], [ratio(1), ratio(3, 2), ratio(2)])
        self.assertEqual([x["value"] for x in b], [ratio(110), ratio(160), ratio(210)])
        self.assertEqual([x["canonicalValue"] for x in b], [ratio(11, 10), ratio(8, 5), ratio(21, 10)])
        rows = self.bundle["comparisons"][0]["result"]["comparison"]["rows"]
        self.assertEqual([x["delta"] for x in rows], [ratio(1, 10)] * 3)
        self.assertTrue(all(x["intervalsOverlap"] for x in rows))
        self.assertEqual(self.bundle["summary"]["counts"], {"complete": 2, "failed": 0, "not-run": 8})
        self.assertEqual(self.bundle["physicalQualification"], "NOT RUN")

    def test_bundle_replay_and_refuse_changed_derived_report(self):
        data = export_lab_bundle(self.bundle, self.schemas)
        self.assertEqual(import_lab_bundle(data, self.schemas), self.bundle)
        self.assertEqual(export_lab_bundle(reference_lab("a" * 40, self.schemas), self.schemas), data)
        for field in ("physicalQualification", "projectDigest", "summary", "comparisons"):
            altered = deepcopy(self.bundle)
            altered[field] = "claimed"
            with self.assertRaises(ProjectError):
                import_lab_bundle(canonical_bytes(altered), self.schemas)

    def test_lossless_table_for_missing_and_large_ticks(self):
        fixture = json.loads((Path(__file__).parent / "fixtures" / "oaif7" /
                              "cross-document-series.example.json").read_text(encoding="utf-8"))
        for document in (fixture["referenceDocument"], fixture["candidateDocument"]):
            raw = export_measurement_table(document, self.schemas)
            self.assertEqual(import_measurement_table(raw, self.schemas), document)
            self.assertEqual(export_measurement_table(import_measurement_table(raw, self.schemas), self.schemas), raw)
            with self.assertRaises(ProjectError):
                import_measurement_table(raw.replace(b"measurement,0,", b"measurement,1,", 1), self.schemas)
            with self.assertRaises(ProjectError):
                import_measurement_table(raw.replace(b"measurement-table/1", b"measurement-table/2", 1), self.schemas)

    def test_compatibility_and_failure_bookkeeping(self):
        implemented = [x["format"] for x in compatibility_catalog() if x["status"] == "implemented"]
        self.assertEqual(implemented, ["oaif.measurement-document/1", "zarc.measurement-table/1", "zarc.flat-measurement-table/1", "OpenLABEL", "OpenLABEL object data", "OpenDRIVE", "ROS 2 .msg", "Yocto IMAGE_MANIFEST", "OpenSCENARIO"])
        experiments = deepcopy(self.bundle["experiments"])
        experiments[1].update(outcome="failed", reason="sample unavailable", document=None, selection=[])
        report = create_lab_bundle(self.bundle["project"], experiments, [], self.schemas)
        self.assertEqual(report["summary"]["counts"]["failed"], 1)
        self.assertEqual(report["summary"]["experiments"][1]["reason"], "sample unavailable")
        with self.assertRaises(ProjectError):
            create_lab_bundle(self.bundle["project"], experiments, self.bundle["comparisonRequests"], self.schemas)

    def test_sweep_and_unit_edit(self):
        project = self.bundle["project"]
        axes = {"initial": [ratio(1), ratio(2)], "increment": [ratio(1, 2), ratio(1)]}
        planned = plan_parameter_sweep(project, "Specimen", axes)
        self.assertEqual(len(planned["cases"]), 4)
        self.assertTrue(all(c["outcome"] == "not-run" for c in planned["cases"]))
        self.assertEqual(planned["cases"][-1]["parameters"][0]["value"], ratio(2))
        with self.assertRaises(ProjectError):
            plan_parameter_sweep(project, "Specimen", {"initial": [ratio(1), ratio(1)]})
        reference = self.bundle["experiments"][0]
        before = deepcopy(reference)
        converted = convert_experiment_unit(project, reference, "M0", "centimetre", self.schemas)
        self.assertEqual(converted["document"]["measurements"][0]["value"], ratio(100))
        self.assertEqual(reference, before)


if __name__ == "__main__":
    unittest.main()
