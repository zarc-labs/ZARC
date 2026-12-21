# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.services.advisory_drill import run_advisory_drill


def policy():
    return {"schema": "zarc.advisory-drill-policy/1", "policy_ref": "advisory-policy-1",
            "severities": ["CRITICAL", "HIGH"], "notification_deadline_days": 7,
            "remediation_deadline_days": 30, "gate": "ZARC-ADOPT-031"}


def advisory(**overrides):
    row = {"advisory_ref": "ADV-1", "source": "fixture", "received_on": "2026-12-01",
           "affected_component": "component-1", "affected_versions": ["1.0"], "severity": "HIGH",
           "disclosure_state": "PUBLIC"}
    row.update(overrides)
    return row


def components():
    return [{"component_id": "component-1", "owner": "owner-1", "version": "1.0",
             "supported": "supported", "distribution": "distributed"}]


class AdvisoryDrillTests(unittest.TestCase):
    def drill(self, rows=None, inventory=None, as_of="2026-12-05", bound_policy=None):
        return run_advisory_drill([advisory()] if rows is None else rows,
                                 components() if inventory is None else inventory,
                                 policy=policy() if bound_policy is None else bound_policy,
                                 as_of=as_of)

    def test_drill_traces_every_stage_without_dispatch(self):
        report = self.drill()
        row = report["advisories"][0]
        self.assertEqual(row["status"], "TRACE_COMPLETE")
        self.assertEqual(row["affected_releases"], ["1.0"])
        self.assertEqual(row["intake"]["intake_record"], "RECORDED_SYNTHETIC")
        self.assertFalse(row["intake"]["source_authenticated"])
        self.assertEqual(row["notification"]["recipient_role"], "owner-1")
        self.assertEqual(row["notification"]["due"], "2026-12-08")
        self.assertFalse(row["notification"]["overdue"])
        self.assertEqual(row["remediation"]["due"], "2026-12-31")
        self.assertEqual(report["gate"], "CLEAR")
        self.assertEqual(report["unresolved_count"], 0)
        self.assertFalse(report["gate_authority"])
        self.assertFalse(report["release_approved"])
        self.assertFalse(report["component_upgraded"])
        self.assertEqual(report["notification_dispatch"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_undetermined_affected_release_blocks_the_gate(self):
        report = self.drill(rows=[advisory(affected_component="component-9")])
        self.assertEqual(report["advisories"][0]["findings"], ["AFFECTED_RELEASE_UNDETERMINED"])
        self.assertEqual(report["advisories"][0]["status"], "HOLD")
        self.assertEqual(report["gate"], "BLOCKED")
        self.assertEqual(report["unresolved_count"], 1)
        self.assertEqual(report["unresolved_findings"][0]["advisory_ref"], "ADV-1")
        self.assertIsNone(report["advisories"][0]["notification"]["recipient_role"])

    def test_overdue_stages_are_reported(self):
        report = self.drill(as_of="2027-01-15")
        row = report["advisories"][0]
        self.assertIn("NOTIFICATION_OVERDUE", row["findings"])
        self.assertIn("REMEDIATION_OVERDUE", row["findings"])
        self.assertTrue(row["notification"]["overdue"])
        self.assertEqual(report["gate"], "BLOCKED")

    def test_triage_and_disclosure_findings(self):
        report = self.drill(rows=[advisory(severity="LOW", disclosure_state="COORDINATED")])
        self.assertIn("TRIAGE_SEVERITY_NOT_IN_SCOPE", report["advisories"][0]["findings"])
        self.assertIn("DISCLOSURE_STATE_OPEN", report["advisories"][0]["findings"])
        self.assertFalse(report["advisories"][0]["triage"]["in_scope"])

    def test_future_intake_and_ended_support(self):
        report = self.drill(rows=[advisory(received_on="2026-12-06")])
        self.assertIn("INTAKE_IN_FUTURE", report["advisories"][0]["findings"])
        inventory = [dict(components()[0], supported="ended")]
        ended = self.drill(inventory=inventory)
        self.assertIn("AFFECTED_COMPONENT_SUPPORT_ENDED", ended["advisories"][0]["findings"])

    def test_invalid_policy_and_entries(self):
        with self.assertRaises(ValueError):
            self.drill(bound_policy=dict(policy(), gate="release"))
        with self.assertRaises(ValueError):
            self.drill(bound_policy=dict(policy(), severities=["UNKNOWN"]))
        with self.assertRaises(ValueError):
            self.drill(as_of="2026-13-01")
        with self.assertRaises(ValueError):
            self.drill(rows=[advisory(received_on="not-a-date")])
        with self.assertRaises(ValueError):
            self.drill(rows=[dict(advisory(), raw_notice="x")])
        with self.assertRaises(ValueError):
            self.drill(rows=[advisory(affected_versions=[])])
        with self.assertRaises(ValueError):
            self.drill(inventory=components() + [dict(components()[0])])
        with self.assertRaises(ValueError):
            self.drill(inventory=[dict(components()[0], distribution="mirror")])


if __name__ == "__main__":
    unittest.main()
