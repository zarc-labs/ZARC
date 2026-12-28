# SPDX-License-Identifier: Apache-2.0
"""Diagnosis record inspection, structured event histories and bundle evidence strength.

Contracts quoted from ZARC-Studio main ``b60e3241d``:
* ``diagnostics/session.mjs:19`` — ``INFORMATION_CLASSES=['SYNTHETIC','SIMULATED','RECORDED','MEASURED']``;
* ``diagnostics/history.mjs:17,20-23,32,48,51`` — the eight closed history kinds, the exact entry
  keys ``schema,sequence,timeMs,kind,informationClass,payload``, the "History clock moved
  backwards" refusal, the page keys and the ``appendOnly`` export statement;
* ``diagnostics/export.mjs:15,45-63`` — the seven bundle sections, the bundle key set, and the
  strength rule that a bundle's class must equal the strongest class present in its classed
  sections, refusing a relabelled bundle with
  "Diagnostic result bundle information class does not match the section evidence".

The identity axes and the reconciliation refusal behaviour are the repository's own, from
``src/engineering/services/diagnostic_identity.py:8-9,44-46`` (ZARC-SVC-008).
"""
import hashlib
import json
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.services.diagnosis_records import (BUNDLE_SECTIONS, HISTORY_KINDS,
                                                    DiagnosticHistory, bundle_results,
                                                    diagnosis_response, information_class_for,
                                                    inspect_event_memory, inspect_records,
                                                    validate_history_entry)

IDENTITY = {"version": 1, "workspaceId": "ws.zarc-lab", "projectId": "prj.p01",
            "sessionGeneration": 0, "sessionId": "ses.virtual-1",
            "providerId": "prov.zarc.virtual-environment", "mode": "synthetic"}
PROVENANCE = {"providerVersion": "4.0.0", "sourceRevision": None, "artifactSha256": None,
              "origin": "Synthetic diagnostic fixture; no target session"}
BUILD = "d" * 64
CONFIG = "e" * 64


def record(source="ecu.body", correlation="corr.lamp", stamp=100, quality="VALID",
           sync="UNSYNCHRONIZED"):
    return {"schema": "zarc.diagnostic-identity/1", "source": source, "epoch": "ep-1",
            "monotonic_timestamp_ms": stamp, "quality": quality, "correlation_id": correlation,
            "build_sha256": BUILD, "configuration_sha256": CONFIG,
            "clock_synchronization": sync}


def sections(memory_class="SIMULATED", health_class="SIMULATED"):
    return {"environment": None,
            "faultMemory": {"schema": "zarc-studio.dtc-memory/1",
                            "informationClass": memory_class, "entries": [],
                            "interpretation": "virtual fault memory", "acceptance": "NOT RUN"},
            "health": {"schema": "zarc-studio.ecu-health-report/1",
                       "informationClass": health_class, "environmentId": "env.virtual-1",
                       "ecus": [], "activeFaultCount": 0, "interpretation": "virtual health",
                       "isolationLabel": "VIRTUAL-ONLY", "acceptance": "NOT RUN"},
            "faultTreeEvaluation": None, "recoveryVerification": None, "history": None,
            "sessionRequestLog": None}


class InspectionTests(unittest.TestCase):
    def test_records_are_inspected_without_being_changed(self):
        records = [record()]
        allocation = {"corr.lamp": ["ecu.body"]}
        result = inspect_records(records, allocation,
                                 expected_allocation_sha256=sha256_object(allocation),
                                 evidence_class="synthetic")
        self.assertEqual(result["schema"], "zarc.diagnosis-inspection/1")
        self.assertEqual(result["identity_axes"][0], "schema")
        self.assertEqual(len(result["identity_axes"]), 9)
        self.assertEqual(result["record_count"], 1)
        self.assertEqual(result["incomplete_correlations"], [])
        self.assertIs(result["target_operation_performed"], False)
        self.assertIs(result["distributed_time_order_verified"], False)
        self.assertIs(result["protected_payload_disclosed"], False)
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["correlations"][0]["records"], records)

    def test_a_missing_source_stays_incomplete(self):
        allocation = {"corr.lamp": ["ecu.body", "ecu.hvac"]}
        result = inspect_records([record()], allocation,
                                 expected_allocation_sha256=sha256_object(allocation),
                                 evidence_class="synthetic")
        self.assertEqual(result["incomplete_correlations"], ["corr.lamp"])
        self.assertEqual(result["correlations"][0]["missing_sources"], ["ecu.hvac"])

    def test_the_reused_reconciler_still_refuses_a_regressing_clock(self):
        # The reconciler's monotonic clock is keyed by (source, epoch), not by record
        # (diagnostic_identity.py:39,44-45), so a regression is only observable across two
        # *distinct* allocations that share one source epoch. Two records under the same
        # (correlation, source) are the duplicate case and are refused first at :37-38, which
        # is why driving that shape here asserted a message the clock gate can never produce.
        allocation = {"corr.lamp": ["ecu.body"], "corr.hvac": ["ecu.body"]}
        with self.assertRaisesRegex(ValueError, "monotonic clock regressed"):
            inspect_records([record(correlation="corr.lamp", stamp=200),
                             record(correlation="corr.hvac", stamp=100)], allocation,
                            expected_allocation_sha256=sha256_object(allocation),
                            evidence_class="synthetic")
        # The gate is a regression test, not a rejection of ordering per se: the same two
        # allocations read forward in the shared epoch are admitted.
        admitted = inspect_records([record(correlation="corr.lamp", stamp=100),
                                    record(correlation="corr.hvac", stamp=200)], allocation,
                                   expected_allocation_sha256=sha256_object(allocation),
                                   evidence_class="synthetic")
        self.assertEqual(admitted["record_count"], 2)
        self.assertEqual(admitted["incomplete_correlations"], [])

    def test_a_duplicate_allocation_within_one_correlation_is_refused(self):
        # Kept separate from the clock case above so both refusal branches stay named and covered:
        # one (correlation, source) pair may be reported once.
        allocation = {"corr.lamp": ["ecu.body"]}
        with self.assertRaisesRegex(ValueError, "unallocated or duplicate correlation"):
            inspect_records([record(stamp=200), record(stamp=100)], allocation,
                            expected_allocation_sha256=sha256_object(allocation),
                            evidence_class="synthetic")

    def test_live_diagnostic_evidence_is_out_of_scope(self):
        with self.assertRaisesRegex(ValueError, "outside this mandate"):
            inspect_records([], {}, expected_allocation_sha256=sha256_object({}),
                            evidence_class="live")

    def test_a_target_operation_refuses_inspection(self):
        allocation = {"corr.lamp": ["ecu.body"]}
        with self.assertRaisesRegex(ValueError, "outside this mandate"):
            inspect_records([record()], allocation,
                            expected_allocation_sha256=sha256_object(allocation),
                            evidence_class="recorded", operation="clear_dtc_on_target")


class HistoryTests(unittest.TestCase):
    def test_entry_keys_and_kinds_are_the_frontend_declared_set(self):
        self.assertEqual(len(HISTORY_KINDS), 8)
        entry = {"schema": "zarc-studio.diagnostic-history-entry/1", "sequence": 0, "timeMs": 10,
                 "kind": "dtc-event", "informationClass": "SIMULATED", "payload": {"code": 1}}
        self.assertEqual(validate_history_entry(entry), entry)
        with self.assertRaises(ValueError):
            validate_history_entry(dict(entry, schema="zarc-studio.other/1"))
        with self.assertRaises(ValueError):
            validate_history_entry(dict(entry, kind="fault-injected-by-hand"))
        with self.assertRaises(ValueError):
            validate_history_entry(dict(entry, informationClass="QUALIFIED"))

    def test_sequence_is_a_global_ordinal_that_survives_trimming(self):
        history = DiagnosticHistory("hist.p01", capacity=2)
        for index in range(4):
            history.append(time_ms=10 + index, kind="session-event",
                           information_class="SIMULATED", payload={"step": index})
        page = history.page()
        self.assertEqual(page["schema"], "zarc-studio.diagnostic-history-page/1")
        self.assertEqual(page["totalEntries"], 2)
        self.assertEqual([row["sequence"] for row in page["entries"]], [2, 3])
        exported = history.export()
        self.assertEqual(exported["schema"], "zarc-studio.diagnostic-history/1")
        self.assertIs(exported["appendOnly"], True)
        self.assertEqual(exported["totalEntries"], 2)
        self.assertEqual(exported["informationClasses"],
                         ["SYNTHETIC", "SIMULATED", "RECORDED", "MEASURED"])

    def test_the_history_clock_may_not_move_backwards(self):
        history = DiagnosticHistory("hist.p01")
        history.append(time_ms=20, kind="health-event", information_class="SIMULATED", payload={})
        with self.assertRaisesRegex(ValueError, "clock moved backwards"):
            history.append(time_ms=19, kind="health-event", information_class="SIMULATED",
                           payload={})

    def test_a_synthetic_history_cannot_carry_measured_evidence(self):
        history = DiagnosticHistory("hist.p01", evidence_class="synthetic")
        with self.assertRaisesRegex(ValueError, "cannot carry MEASURED"):
            history.append(time_ms=1, kind="dtc-event", information_class="MEASURED", payload={})

    def test_strongest_class_reports_the_evidence_that_is_actually_present(self):
        history = DiagnosticHistory("hist.p01", evidence_class="recorded")
        history.append(time_ms=1, kind="dtc-event", information_class="RECORDED", payload={})
        history.append(time_ms=2, kind="health-event", information_class="SYNTHETIC", payload={})
        self.assertEqual(history.strongest_class(), "RECORDED")
        self.assertEqual(information_class_for("live"), "MEASURED")
        self.assertIsNone(information_class_for("unavailable"))


class BundleTests(unittest.TestCase):
    def test_a_bundle_carries_exactly_the_seven_declared_sections(self):
        self.assertEqual(len(BUNDLE_SECTIONS), 7)
        result = bundle_results("env.virtual-1", "SIMULATED", sections())
        bundle = result["bundle"]
        self.assertEqual(bundle["schema"], "zarc-studio.diagnostic-results/1")
        self.assertEqual(set(bundle), {"schema", "environmentId", "informationClass", "sections",
                                       "provenance", "acceptance"})
        self.assertEqual(bundle["acceptance"], "NOT RUN")
        self.assertEqual(result["strongest_section_class"], "SIMULATED")
        self.assertIs(result["class_upgraded"], False)
        self.assertIs(result["target_operation_performed"], False)

    def test_a_bundle_may_not_be_labelled_above_its_strongest_section(self):
        with self.assertRaisesRegex(ValueError, "does not match the section evidence"):
            bundle_results("env.virtual-1", "SIMULATED",
                           sections(memory_class="RECORDED"))

    def test_every_section_name_is_required(self):
        missing = {key: value for key, value in sections().items() if key != "health"}
        with self.assertRaisesRegex(ValueError, "exactly the declared sections"):
            bundle_results("env.virtual-1", "SIMULATED", missing)

    def test_a_section_must_declare_its_own_schema(self):
        wrong = sections()
        wrong["faultMemory"]["schema"] = "zarc-studio.other/1"
        with self.assertRaisesRegex(ValueError, "does not declare the expected schema"):
            bundle_results("env.virtual-1", "SIMULATED", wrong)

    def test_a_bundle_without_any_classed_section_is_refused(self):
        bare = sections()
        bare["faultMemory"] = None
        bare["health"] = None
        with self.assertRaisesRegex(ValueError, "no classed sections"):
            bundle_results("env.virtual-1", "SIMULATED", bare)


class EventMemoryTests(unittest.TestCase):
    def snapshot(self):
        return {"schema": "zarc.synthetic-diagnostic-memory/1", "policy_sha256": "f" * 64,
                "fixture_time_ms": 5000,
                "history": {"FIXTURE_LAMP": {"stored": True, "occurrences": 1,
                                             "freeze_frame": {"fixture_time_ms": 4000,
                                                             "measurement": 17}}}}

    def digest(self, record):
        raw = json.dumps(record, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def test_a_pinned_snapshot_inspects_to_an_explicit_report(self):
        snapshot = self.snapshot()
        result = inspect_event_memory(snapshot, self.digest(snapshot))
        self.assertEqual(result["schema"], "zarc.diagnosis-event-memory/1")
        self.assertEqual(result["event_count"], 1)
        self.assertEqual(result["stored_count"], 1)
        self.assertEqual(result["events"][0]["occurrences"], 1)
        self.assertIs(result["events"][0]["measurement_explicit"], True)
        self.assertEqual(result["persistence"], "EXPLICIT_SNAPSHOT_ONLY")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_an_unpinned_or_tampered_snapshot_is_refused(self):
        snapshot = self.snapshot()
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            inspect_event_memory(snapshot, "0" * 64)
        tampered = self.snapshot()
        tampered["history"]["FIXTURE_LAMP"]["occurrences"] = 2
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            inspect_event_memory(tampered, self.digest(snapshot))

    def test_a_stored_event_without_a_freeze_frame_is_refused(self):
        snapshot = self.snapshot()
        snapshot["history"]["FIXTURE_LAMP"]["freeze_frame"] = None
        with self.assertRaisesRegex(ValueError, "invalid historical freeze frame"):
            inspect_event_memory(snapshot, self.digest(snapshot))

    def test_only_synthetic_memories_are_inspectable_through_this_path(self):
        snapshot = self.snapshot()
        with self.assertRaisesRegex(ValueError, "synthetic fixture"):
            inspect_event_memory(snapshot, self.digest(snapshot), evidence_class="recorded")


class ResponseTests(unittest.TestCase):
    def test_end_to_end_response_binds_bundle_provenance_and_class(self):
        result = diagnosis_response("synthetic", "env.virtual-1", sections(), identity=IDENTITY,
                                    provenance=PROVENANCE)
        self.assertEqual(result["kind"], "diagnosis-bundle")
        self.assertEqual(result["evidence_class"], "synthetic")
        self.assertEqual(result["information_class"], "SIMULATED")
        self.assertEqual(len(result["payload_sha256"]), 64)
        self.assertEqual(result["retained"], 7)
        self.assertIs(result["physical_authority"], False)
        self.assertIs(result["target_operation_performed"], False)
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_unavailable_evidence_reports_the_absence_instead_of_a_bundle(self):
        with self.assertRaisesRegex(ValueError, "carries no diagnosable sections"):
            diagnosis_response("unavailable", "env.virtual-1", sections(), identity=IDENTITY,
                               provenance=dict(PROVENANCE))


if __name__ == "__main__":
    unittest.main()
