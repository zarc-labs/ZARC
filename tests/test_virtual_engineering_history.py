# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
import unittest

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES
from engineering.local_exchange.serialization import canonical_bytes, sha256_object
from engineering.integration.virtual_engineering_project import ProjectError
from engineering.integration.virtual_engineering_lab import reference_lab
from engineering.integration.virtual_engineering_history import (
    create_history, validate_history, append_project_revision, append_experiment,
    resolve_historical_experiment, export_history, import_history,
)


class EngineeringHistoryTests(unittest.TestCase):
    def setUp(self):
        self.schemas = {k: json.loads(SCHEMA_BYTES[k]) for k in
                        ("measurement-document", "semantic-library", "timing")}
        self.bundle = reference_lab("a" * 40, self.schemas)
        self.project = self.bundle["project"]
        self.experiments = self.bundle["experiments"]
        self.history = create_history([self.project], self.experiments, self.schemas)

    def test_round_trip_and_recomputed_summary(self):
        encoded = export_history(self.history, self.schemas)
        self.assertEqual(import_history(encoded, self.schemas), self.history)
        self.assertEqual(export_history(import_history(encoded, self.schemas), self.schemas), encoded)
        self.assertEqual(self.history["summary"][0]["counts"], {"complete": 2, "failed": 0, "not-run": 8})
        self.assertEqual(self.history["externalQualification"], "NOT RUN")
        for field in ("currentDigest", "summary", "externalQualification"):
            altered = deepcopy(self.history)
            altered[field] = "altered"
            with self.assertRaises(ProjectError):
                import_history(canonical_bytes(altered), self.schemas)

    def test_revision_retains_old_results_without_carrying_acceptance(self):
        original = deepcopy(self.history)
        next_project = deepcopy(self.project)
        next_project["sourceRevision"] = "b" * 40
        next_project["parameters"][0]["default"] = {"numerator": "2", "denominator": "1"}
        revised = append_project_revision(self.history, next_project, self.schemas)
        self.assertEqual(self.history, original)
        self.assertEqual(revised["experiments"], self.history["experiments"])
        self.assertEqual(revised["summary"][0]["revisionState"], "historical")
        self.assertEqual(revised["summary"][1]["counts"], {"complete": 0, "failed": 0, "not-run": 0})
        self.assertEqual(revised["revisions"][1]["changes"]["sections"]["parameters"]["changed"], ["initial"])
        old = resolve_historical_experiment(revised, "Baseline", self.schemas)
        self.assertEqual(old["project"], self.project)
        self.assertFalse(old["isCurrentRevision"])
        self.assertEqual(old["evidenceApplicability"], "NOT ASSESSED")
        self.assertEqual(revised["revisions"][1]["previousDigest"], self.history["currentDigest"])

    def test_append_new_result_and_reject_identity_conflicts(self):
        next_project = deepcopy(self.project)
        next_project["name"] = "Revision 2"
        revised = append_project_revision(self.history, next_project, self.schemas)
        new_record = deepcopy(self.experiments[-1])
        new_record.update(id="NewResult", projectDigest=sha256_object(next_project))
        final = append_experiment(revised, new_record, self.schemas)
        self.assertEqual(final["summary"][1]["counts"]["not-run"], 1)
        self.assertTrue(resolve_historical_experiment(final, "NewResult", self.schemas)["isCurrentRevision"])
        with self.assertRaises(ProjectError):
            append_experiment(final, new_record, self.schemas)
        with self.assertRaises(ProjectError):
            append_project_revision(final, self.project, self.schemas)
        with self.assertRaises(ProjectError):
            append_experiment(self.history, new_record, self.schemas)
        other = deepcopy(self.project)
        other["id"] = "AnotherProject"
        with self.assertRaises(ProjectError):
            append_project_revision(final, other, self.schemas)

    def test_refuse_changed_revision_and_result_derived_fields(self):
        for edit in (lambda h: h["revisions"][0].update(ordinal=1),
                     lambda h: h["experiments"][0].update(digest="a" * 64),
                     lambda h: h.update(oaifEdition="6.0.0")):
            altered = deepcopy(self.history)
            edit(altered)
            with self.assertRaises(ProjectError):
                validate_history(altered, self.schemas)

    def test_unit_edit_retains_historical_source_and_new_identity(self):
        from engineering.integration.virtual_engineering_history import append_unit_edited_experiment
        revised_project = deepcopy(self.project)
        revised_project["name"] = "Second revision"
        revised = append_project_revision(self.history, revised_project, self.schemas)
        before = deepcopy(revised)
        result = append_unit_edited_experiment(revised, "Baseline", "BaselineCentimetres", "M0", "centimetre", self.schemas)
        edited = resolve_historical_experiment(result["history"], "BaselineCentimetres", self.schemas)
        self.assertFalse(edited["isCurrentRevision"])
        self.assertEqual(edited["experiment"]["document"]["measurements"][0]["value"], {"numerator": "100", "denominator": "1"})
        self.assertEqual(edited["experiment"]["document"]["measurements"][0]["unit"], "centimetre")
        self.assertEqual(resolve_historical_experiment(result["history"], "Baseline", self.schemas)["experiment"], self.experiments[0])
        evidence = result["derivation"]
        self.assertEqual(evidence["sourceDigest"], sha256_object(self.experiments[0]))
        self.assertEqual(evidence["resultDigest"], sha256_object(edited["experiment"]))
        self.assertEqual(evidence["independentQualification"], "NOT RUN")
        self.assertEqual(revised, before)
        self.assertEqual(import_history(export_history(result["history"], self.schemas), self.schemas), result["history"])
        for source, target in (("AAOSEvidence", "New"), ("Baseline", "Variant")):
            with self.assertRaises(ProjectError):
                append_unit_edited_experiment(revised, source, target, "M0", "centimetre", self.schemas)


if __name__ == "__main__":
    unittest.main()
