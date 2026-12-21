# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded lifecycle-incident reference (ZARC-SEC-001.1).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
incident. The reference identifies affected artifacts, assigns the accountable
owner, requires authorization and records support updates, but grants no
authority and asserts no real incident response; residual-risk decisions and
independent review remain external obligations.
"""
import unittest

from engineering.services.lifecycle_incident import LifecycleIncident, IncidentRejection


class LifecycleIncidentTests(unittest.TestCase):
    def build(self):
        return LifecycleIncident(owner="security-owner",
                                 artifacts=("component-a", "component-b", "config-c"))

    def test_incident_identifies_affected_and_assigns_owner(self):
        incident = self.build()
        result = incident.raise_incident("incident-1", affected=["component-a", "config-c"],
                                         reporter="analyst")
        self.assertEqual(result["state"], "OPEN")
        self.assertEqual(result["owner"], "security-owner")
        self.assertEqual(result["affected"], ["component-a", "config-c"])
        self.assertFalse(result["authority_granted"])

    def test_authorization_by_owner(self):
        incident = self.build()
        incident.raise_incident("incident-1", affected=["component-a"], reporter="analyst")
        result = incident.authorize("incident-1", actor="security-owner", authorized=True)
        self.assertEqual(result["state"], "AUTHORIZED")

    def test_authorization_by_non_owner_refused(self):
        incident = self.build()
        incident.raise_incident("incident-1", affected=["component-a"], reporter="analyst")
        with self.assertRaises(IncidentRejection):
            incident.authorize("incident-1", actor="intruder", authorized=True)

    def test_unauthorized_authorization_refused(self):
        incident = self.build()
        incident.raise_incident("incident-1", affected=["component-a"], reporter="analyst")
        with self.assertRaises(IncidentRejection):
            incident.authorize("incident-1", actor="security-owner", authorized=False)

    def test_support_record_update_by_owner(self):
        incident = self.build()
        incident.raise_incident("incident-1", affected=["component-a"], reporter="analyst")
        incident.authorize("incident-1", actor="security-owner", authorized=True)
        result = incident.update_support("incident-1", actor="security-owner",
                                         note="patch staged for component-a")
        self.assertEqual(result["state"], "SUPPORT_UPDATED")
        self.assertEqual(len(result["support_updates"]), 1)

    def test_support_update_by_non_owner_refused(self):
        incident = self.build()
        incident.raise_incident("incident-1", affected=["component-a"], reporter="analyst")
        with self.assertRaises(IncidentRejection):
            incident.update_support("incident-1", actor="intruder", note="note")

    def test_unknown_incident_refused(self):
        incident = self.build()
        with self.assertRaises(IncidentRejection):
            incident.authorize("incident-missing", actor="security-owner", authorized=True)

    def test_unknown_affected_artifact_refused(self):
        incident = self.build()
        with self.assertRaises(IncidentRejection):
            incident.raise_incident("incident-1", affected=["component-z"], reporter="analyst")

    def test_duplicate_incident_refused(self):
        incident = self.build()
        incident.raise_incident("incident-1", affected=["component-a"], reporter="analyst")
        with self.assertRaises(IncidentRejection):
            incident.raise_incident("incident-1", affected=["component-a"], reporter="analyst")

    def test_report_counts_and_no_authority(self):
        incident = self.build()
        incident.raise_incident("incident-1", affected=["component-a"], reporter="analyst")
        incident.authorize("incident-1", actor="security-owner", authorized=True)
        incident.update_support("incident-1", actor="security-owner", note="note")
        report = incident.report()
        self.assertEqual(report["incidents"], 1)
        self.assertEqual(report["support_updates"], 1)
        self.assertFalse(report["authority_granted"])
        self.assertEqual(report["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
