# SPDX-License-Identifier: Apache-2.0
"""Bounded security-event admission, retention, loss reporting and review authority fixtures."""
import hashlib
import json
import unittest

from engineering.platform.security_events import (EVENT_CLASSES, MAX_CLASSES, MAX_EVENTS,
                                                 MAX_REASON, MAX_VALUE, RECORD_FIELDS,
                                                 RESPONSE_ACTIONS, SCHEMA, UNBOUNDED,
                                                 SecurityEvents)


class SecurityEventsTests(unittest.TestCase):
    def setUp(self):
        self.scope = ("authentication_denied", "authorization_denied", "integrity_check_failed",
                      "policy_violation", "isolation_pressure")

    def model(self, retention=2, *, scope=None, capacity=4):
        return SecurityEvents(self.scope if scope is None else scope, retention, capacity=capacity)

    def test_approved_scope_admission_and_ordering(self):
        model = self.model(scope=EVENT_CLASSES, capacity=MAX_EVENTS)
        for index, token in enumerate(EVENT_CLASSES):
            with self.subTest(event_class=token):
                status, sequence = model.record(token, index)
                self.assertEqual(status, "OK")
                self.assertEqual(sequence, index + 1)
        rows = model.events()
        self.assertEqual([row["record"]["sequence"] for row in rows],
                         list(range(1, len(EVENT_CLASSES) + 1)))
        self.assertEqual([row["record"]["class"] for row in rows], list(EVENT_CLASSES))
        self.assertEqual(model.report()["counts"]["retained"], len(EVENT_CLASSES))

    def test_scope_and_bound_construction_reject_unallocated_models(self):
        for scope, retention, capacity in (
            ((), 2, 4), (EVENT_CLASSES * 2, 2, 4), (("not_allocated",), 2, 4),
            ((None,), 2, 4), ("policy_violation", 2, 4),
            (("policy_violation", "policy_violation"), 2, 4),
            ("policy_violation", -1, 4), ("policy_violation", True, 4),
            ("policy_violation", MAX_VALUE + 1, 4), ("policy_violation", "BOUNDED", 4),
            ("policy_violation", 2, 0), ("policy_violation", 2, MAX_EVENTS + 1),
            ("policy_violation", 2, True)):
            with self.subTest(scope=scope, retention=retention, capacity=capacity):
                with self.assertRaises(ValueError):
                    SecurityEvents(scope, retention, capacity=capacity)
        self.assertLessEqual(len(EVENT_CLASSES), MAX_CLASSES)

    def test_single_class_scope_is_admitted_at_the_lower_bound(self):
        """One approved class is a legal scope; the guard's minimum is asserted here.

        Every other fixture in this file builds a scope of five or ten classes,
        so `1 <= len(approved_classes)` was only ever exercised strictly above
        its lower bound: tightening it to `1 <` left the suite green. The
        complementary upper equality `len <= MAX_CLASSES` is not constructible
        while `len(EVENT_CLASSES)` is below `MAX_CLASSES`, because a longer
        scope trips the membership or duplicate guard first; the size relation
        itself is asserted in
        `test_scope_and_bound_construction_reject_unallocated_models`.
        """
        model = self.model(scope=("policy_violation",))
        self.assertEqual(model.report()["scope"], ["policy_violation"])
        self.assertEqual(model.record("policy_violation", 3), ("OK", 1))
        self.assertEqual(model.record("authentication_denied", 4), ("UNKNOWN_CLASS", None))
        self.assertEqual(model.report()["counts"]["recorded"], 1)
        self.assertEqual(model.report()["counts"]["refused"], 1)
        self.assertEqual([row["record"]["class"] for row in model.events()], ["policy_violation"])
        other = self.model(scope=("authentication_denied",))
        self.assertEqual(other.record("policy_violation", 1), ("UNKNOWN_CLASS", None))

    def test_single_event_capacity_is_admitted_at_the_lower_bound(self):
        """One slot is a legal buffer; the capacity guard's minimum is asserted here.

        Fixtures here carry capacity four or MAX_EVENTS, so `1 <= capacity` was
        exercised only strictly above its lower bound; tightening it to `1 <`
        refuses the smallest admissible model and nothing in this suite said so.
        """
        model = self.model(capacity=1)
        self.assertEqual(model.report()["capacity"], 1)
        self.assertEqual(model.record("policy_violation", 1), ("OK", 1))
        self.assertEqual(model.record("policy_violation", 2), ("FULL", None))
        counts = model.report()["counts"]
        self.assertEqual((counts["recorded"], counts["retained"], counts["dropped"]), (1, 1, 1))
        self.assertEqual(model.report()["loss_report"]["verdict"], "INCOMPLETE")

    def test_unknown_class_refuses_without_changing_accounting(self):
        model = self.model()
        model.record("policy_violation", 0)
        events, recorded = model.events(), model.report()["counts"]["recorded"]
        for token in ("secure_boot_mismatch", "", "POLICY_VIOLATION", "policy_violation ", 7):
            with self.subTest(token=token):
                self.assertEqual(model.record(token, 1), ("UNKNOWN_CLASS", None))
        self.assertEqual(model.events(), events)
        self.assertEqual(model.report()["counts"]["recorded"], recorded)
        self.assertEqual(model.report()["counts"]["refused"], 5)

    def test_malformed_position_and_reason_are_boundary_errors(self):
        model = self.model()
        for epoch in (True, "1", 1.0, None, -1, MAX_VALUE + 1):
            with self.subTest(epoch=epoch):
                with self.assertRaises(ValueError):
                    model.record("policy_violation", epoch)
        for detail in (True, 1, b"bytes", "", "y" * (MAX_REASON + 1)):
            with self.subTest(detail=detail):
                with self.assertRaises(ValueError):
                    model.record("policy_violation", 1, detail=detail)
        self.assertEqual(model.report()["counts"]["recorded"], 0)
        self.assertEqual(model.events(), [])

    def test_capacity_drops_new_and_latches_pressure(self):
        model = self.model(retention=UNBOUNDED, capacity=3)
        for index in range(3):
            self.assertEqual(model.record("policy_violation", index)[0], "OK")
        events = model.events()
        self.assertEqual(model.record("policy_violation", 3), ("FULL", None))
        self.assertEqual(model.events(), events)
        self.assertEqual(model.report()["counts"]["dropped"], 1)
        self.assertEqual(model.report()["counts"]["recorded"], 3)
        self.assertTrue(model.report()["pressure"])
        self.assertEqual(model.sweep(MAX_VALUE), 0)
        self.assertEqual(model.record("policy_violation", 4), ("FULL", None))
        self.assertTrue(model.report()["pressure"])

    def test_retention_horizon_expires_counted_events(self):
        model = self.model(retention=2, capacity=MAX_EVENTS)
        for index in range(6):
            self.assertEqual(model.record("policy_violation", index)[0], "OK")
        self.assertEqual(model.sweep(4), 3)
        self.assertEqual([row["record"]["position"] for row in model.events()], [3, 4, 5])
        self.assertEqual(model.sweep(4), 0)
        report = model.report()
        self.assertEqual(report["retention"], 2)
        self.assertEqual(report["counts"]["expired"], 3)
        self.assertEqual(report["counts"]["retained"], report["counts"]["recorded"] - 3)
        unbounded = self.model(retention=UNBOUNDED)
        unbounded.record("policy_violation", 0)
        self.assertEqual(unbounded.sweep(MAX_VALUE), 0)
        self.assertEqual(unbounded.report()["retention"], UNBOUNDED)
        with self.assertRaises(ValueError):
            unbounded.sweep("now")

    def test_events_are_digest_pinned_and_tampering_is_refused(self):
        model = self.model(retention=UNBOUNDED, capacity=MAX_EVENTS)
        model.record("policy_violation", 1, detail="denied escalation")
        rows = model.events()
        self.assertEqual([set(row) for row in rows], [{"record", "record_sha256"}])
        self.assertEqual(list(rows[0]["record"]), list(RECORD_FIELDS))
        self.assertEqual(rows[0]["record_sha256"], hashlib.sha256(json.dumps(
            rows[0]["record"], sort_keys=True, separators=(",", ":"),
            allow_nan=False).encode("utf-8")).hexdigest())
        self.assertEqual(model.verify_events(rows), [row["record"] for row in rows])
        rows[0]["record"]["class"] = "authentication_denied"
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            model.verify_events(rows)
        for bad in ({"record": {"schema": SCHEMA}},
                    {"record": {}, "record_sha256": "0" * 64, "extra": 1},
                    {"record": {}, "record_sha256": "0" * 64},
                    {"record": {"schema": SCHEMA, "version": 2, "class": "policy_violation",
                                "sequence": 1, "position": 1, "reason": None},
                     "record_sha256": hashlib.sha256(json.dumps(
                         {"schema": SCHEMA, "version": 2, "class": "policy_violation",
                          "sequence": 1, "position": 1, "reason": None}, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    model.verify_events([bad])
        with self.assertRaises(ValueError):
            model.verify_events({"record": {}})

    def test_response_authority_and_incident_review_records(self):
        model = self.model(retention=UNBOUNDED, capacity=MAX_EVENTS)
        sequence = model.record("authorization_denied", 5)[1]
        self.assertEqual(model.ack(sequence, "TRIAGE"), ("NO_AUTHORITY", None))
        for identity in ("", " leading", "a" * 129, "under_score!", None, 7):
            with self.subTest(identity=identity):
                with self.assertRaises(ValueError):
                    model.set_reviewer(identity)
        self.assertEqual(model.set_reviewer("sec-owner_1"), "sec-owner_1")
        self.assertEqual(model.ack(sequence, "DISCARD"), ("UNKNOWN_ACTION", None))
        self.assertEqual(model.ack(sequence + 10, "TRIAGE"), ("UNKNOWN_EVENT", None))
        self.assertEqual(model.ack(sequence, "CONTAIN"), ("OK", sequence))
        self.assertEqual(model.ack(sequence, "CLOSE"), ("CONFLICT", None))
        review = model.report()["review"]
        self.assertEqual(review["acknowledged"], 1)
        self.assertEqual(review["retained_unacknowledged"], 0)
        self.assertEqual([(row["reviewer"], row["sequence"], row["action"])
                          for row in review["acknowledgments"]],
                         [("sec-owner_1", sequence, "CONTAIN")])
        self.assertEqual(len(RESPONSE_ACTIONS), 6)

    def test_review_ledger_outlives_retention_as_accountability(self):
        model = self.model(retention=1, capacity=MAX_EVENTS)
        first = model.record("isolation_pressure", 0)[1]
        second = model.record("isolation_pressure", 4)[1]
        third = model.record("isolation_pressure", 0)[1]
        model.set_reviewer("reviewer-1")
        self.assertEqual(model.ack(first, "TRIAGE"), ("OK", first))
        self.assertEqual(model.sweep(4), 2)
        self.assertEqual(model.ack(first, "CLOSE"), ("CONFLICT", None))
        self.assertEqual(model.ack(third, "CLOSE"), ("EXPIRED", None))
        self.assertEqual(model.report()["review"]["acknowledged"], 1)
        self.assertEqual(model.report()["review"]["retained_unacknowledged"], 1)
        self.assertEqual(model.ack(999, "CLOSE"), ("UNKNOWN_EVENT", None))
        self.assertEqual(model.events()[0]["record"]["sequence"], second)

    def test_loss_report_demotes_completeness_and_report_is_detached(self):
        model = self.model(retention=UNBOUNDED, capacity=2)
        model.record("policy_violation", 0)
        model.set_reviewer("reviewer-1")
        model.ack(1, "TRIAGE")
        self.assertEqual(model.report()["loss_report"]["verdict"], "COMPLETE")
        self.assertFalse(model.report()["loss_report"]["pressure"])
        self.assertEqual(model.report()["loss_report"]["dropped"], 0)
        model.record("policy_violation", 1)
        model.record("policy_violation", 2)
        report = model.report()
        self.assertEqual(report["schema"], SCHEMA)
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["loss_report"]["verdict"], "INCOMPLETE")
        self.assertTrue(report["loss_report"]["pressure"])
        for axis in ("scope_approval", "producer_authentication", "reviewer_authentication",
                     "retention_enforcement", "transport_protection", "response_execution",
                     "critical_execution_impact"):
            with self.subTest(axis=axis):
                self.assertIn(report[axis], ("NOT VERIFIED", "NOT ASSESSED"))
        report["counts"]["recorded"] = 0
        report["scope"].clear()
        report["review"]["acknowledgments"].clear()
        report["loss_report"]["pressure"] = False
        events = model.events()
        events[0]["record"]["reason"] = "mutated"
        events.clear()
        after = model.report()
        self.assertEqual(after["counts"]["recorded"], 2)
        self.assertEqual(after["scope"], sorted(self.scope))
        self.assertEqual(len(after["review"]["acknowledgments"]), 1)
        self.assertTrue(after["loss_report"]["pressure"])
        self.assertEqual(after["acceptance"], "NOT RUN")
        self.assertEqual(len(model.events()), 2)
        self.assertEqual(model.events()[0]["record"]["reason"], None)

    def test_data_minimization_keeps_a_fixed_bounded_field_set(self):
        model = self.model(retention=UNBOUNDED, capacity=MAX_EVENTS)
        self.assertEqual(model.record("policy_violation", 3, detail="y" * MAX_REASON)[0], "OK")
        self.assertEqual(model.record("integrity_check_failed", 4)[0], "OK")
        records = model.verify_events(model.events())
        self.assertEqual([sorted(row) for row in records], [sorted(RECORD_FIELDS)] * 2)
        self.assertEqual(records[0]["schema"], SCHEMA)
        self.assertEqual(records[0]["version"], 1)
        self.assertLessEqual(len(records[0]["reason"]), MAX_REASON)
        self.assertIsNone(records[1]["reason"])
        self.assertNotIn("payload", records[0])

    def test_reconcile_confirms_generated_retained_expired_accounting(self):
        model = self.model(retention=2, capacity=MAX_EVENTS)
        for index in range(6):
            self.assertEqual(model.record("policy_violation", index)[0], "OK")
        self.assertEqual(model.sweep(4), 3)
        model.set_reviewer("reviewer-1")
        sequence = model.events()[0]["record"]["sequence"]
        self.assertEqual(model.ack(sequence, "TRIAGE")[0], "OK")
        result = model.reconcile()
        self.assertEqual(result["verdict"], "RECONCILED")
        self.assertTrue(all(item["status"] == "PASS" for item in result["checks"]))
        self.assertEqual(result["counts"], {"recorded": 6, "retained": 3, "dropped": 0,
                                            "expired": 3, "refused": 0})
        self.assertEqual(result["acceptance"], "NOT RUN")
        result["counts"]["recorded"] = 0
        self.assertEqual(model.reconcile()["counts"]["recorded"], 6)

    def test_unavailable_provider_refuses_admission_and_counts(self):
        model = self.model(retention=UNBOUNDED, capacity=MAX_EVENTS)
        self.assertEqual(model.record("policy_violation", 0)[0], "OK")
        events = model.events()
        self.assertIs(model.set_provider(False), False)
        for token in ("policy_violation", "not_in_scope"):
            with self.subTest(token=token):
                self.assertEqual(model.record(token, 1), ("PROVIDER_UNAVAILABLE", None))
        self.assertEqual(model.report()["counts"]["refused"], 2)
        self.assertEqual(model.events(), events)
        self.assertEqual(model.report()["counts"]["recorded"], 1)
        self.assertIs(model.set_provider(True), True)
        self.assertEqual(model.record("policy_violation", 2)[0], "OK")
        for bad in ("yes", 1, None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    model.set_provider(bad)

    def test_unauthorized_disclosure_is_refused_and_authorized_export_is_detached(self):
        model = self.model(retention=UNBOUNDED, capacity=MAX_EVENTS)
        model.record("policy_violation", 1, detail="denied escalation")
        self.assertEqual(model.export(reviewer=None), ("UNAUTHORIZED_DISCLOSURE", None))
        self.assertEqual(model.report()["counts"]["refused"], 1)
        model.set_reviewer("reviewer-1")
        self.assertEqual(model.export(reviewer="other"), ("UNAUTHORIZED_DISCLOSURE", None))
        self.assertEqual(model.report()["counts"]["refused"], 2)
        status, rows = model.export(reviewer="reviewer-1")
        self.assertEqual(status, "OK")
        self.assertEqual(len(rows), 1)
        rows[0]["record"]["reason"] = "mutated"
        rows.clear()
        self.assertEqual(model.events()[0]["record"]["reason"], "denied escalation")
        self.assertEqual(model.report()["counts"]["refused"], 2)


if __name__ == "__main__":
    unittest.main()
