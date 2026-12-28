# SPDX-License-Identifier: Apache-2.0
"""Evidence-class separation and provenance for the Z-WP11 measurement data services.

Expectations are source-backed and independent of the implementation under test:
* the four-class vocabulary and the recorded-never-satisfies-live rule come from the campaign
  mandate (SHARED.md scope boundary: "keep operations / terminal result / provider health /
  frontend display state as separate axes") and ZARC-ENG-016 in
  ``docs/traceability/reports/master-rtm.csv`` ("distinguish its retained record from engineering
  exports and simulations");
* the identity and provenance field sets are read from ZARC-Studio main ``b60e3241d``
  (``core/contracts.mjs:1133``, ``:1120``, ``lab/measurement.mjs:29-33``);
* the bundle strength rule is ``diagnostics/export.mjs:59-63``.
"""
import unittest

from engineering.services.measurement_evidence import (EVIDENCE_CLASSES, EVIDENCE_RANK,
                                                       EXECUTION_MODES, STUDIO_INFORMATION_CLASSES,
                                                       admit, envelope, require_not_physical,
                                                       strongest, validate_execution_identity,
                                                       validate_provenance)
from engineering.services.measurement_evidence import MeasurementRejection

IDENTITY = {"version": 1, "workspaceId": "ws.zarc-lab", "projectId": "prj.p01",
            "sessionGeneration": 0, "sessionId": "ses.virtual-1",
            "providerId": "prov.zarc.virtual-environment", "mode": "synthetic"}
PROVENANCE = {"providerVersion": "4.0.0", "sourceRevision": None, "artifactSha256": None,
              "origin": "Virtual environment; no physical target involvement"}
DIGEST = "a" * 64


class EvidenceClassTests(unittest.TestCase):
    def test_four_classes_closed_and_ranked(self):
        self.assertEqual(set(EVIDENCE_CLASSES), {"live", "recorded", "synthetic", "unavailable"})
        self.assertEqual(len(EVIDENCE_CLASSES), 4)
        # Authority ordering, stated as a requirement: live > recorded > synthetic > unavailable.
        self.assertLess(EVIDENCE_RANK["synthetic"], EVIDENCE_RANK["recorded"])
        self.assertLess(EVIDENCE_RANK["recorded"], EVIDENCE_RANK["live"])
        self.assertEqual(len(STUDIO_INFORMATION_CLASSES), 4)
        self.assertEqual(set(EXECUTION_MODES), {"synthetic", "recorded", "native-host", "emulated"})

    def test_recorded_never_fills_live(self):
        self.assertEqual(admit("recorded", "recorded"), "recorded")
        for provided in ("recorded", "synthetic", "unavailable"):
            with self.assertRaisesRegex(ValueError, "cannot fill a live slot"):
                admit("live", provided)

    def test_synthetic_slot_is_not_filled_by_live_either(self):
        # Exact matching is deliberate: it also stops live samples being laundered into a
        # synthetic-only regression comparison.
        with self.assertRaisesRegex(ValueError, "would downgrade"):
            admit("synthetic", "live")

    def test_unknown_class_refused(self):
        with self.assertRaises(MeasurementRejection):
            admit("live", "best-effort")

    def test_strongest_is_the_label_a_bundle_must_carry(self):
        self.assertEqual(strongest(["synthetic", "recorded", "synthetic"]), "recorded")
        self.assertEqual(strongest(["synthetic"]), "synthetic")
        with self.assertRaises(ValueError):
            strongest([])

    def test_constraint_is_carried_on_the_refusal(self):
        with self.assertRaises(MeasurementRejection) as caught:
            admit("live", "recorded")
        self.assertEqual(caught.exception.constraint, "evidence-class")
        self.assertIsInstance(caught.exception, ValueError)


class IdentityAndProvenanceTests(unittest.TestCase):
    def test_identity_accepts_the_frontend_seven_axes(self):
        self.assertEqual(validate_execution_identity(IDENTITY), IDENTITY)

    def test_identity_refuses_extra_or_missing_keys(self):
        extra = dict(IDENTITY, evidence_class="synthetic")
        with self.assertRaises(ValueError):
            validate_execution_identity(extra)
        missing = {key: value for key, value in IDENTITY.items() if key != "providerId"}
        with self.assertRaises(ValueError):
            validate_execution_identity(missing)

    def test_identity_refuses_unknown_mode_and_negative_generation(self):
        with self.assertRaises(ValueError):
            validate_execution_identity(dict(IDENTITY, mode="real-vehicle"))
        with self.assertRaises(ValueError):
            validate_execution_identity(dict(IDENTITY, sessionGeneration=-1))

    def test_provenance_requires_pinned_semver_and_null_or_hex_ids(self):
        self.assertEqual(validate_provenance(PROVENANCE), PROVENANCE)
        with self.assertRaises(ValueError):
            validate_provenance(dict(PROVENANCE, providerVersion="v4"))
        with self.assertRaises(ValueError):
            validate_provenance(dict(PROVENANCE, artifactSha256="Z" * 64))
        with self.assertRaises(ValueError):
            validate_provenance(dict(PROVENANCE, sourceRevision="deadbeef"))

    def test_provenance_origin_text_is_never_empty(self):
        with self.assertRaises(ValueError):
            validate_provenance(dict(PROVENANCE, origin=""))


class EnvelopeTests(unittest.TestCase):
    def test_envelope_binds_class_provenance_and_digest(self):
        record = envelope("measurement-stream", "synthetic", IDENTITY, PROVENANCE, DIGEST,
                          basis="SIMULATED")
        self.assertEqual(record["schema"], "zarc.measurement-envelope/1")
        self.assertEqual(record["evidence_class"], "synthetic")
        self.assertEqual(record["information_class"], "SIMULATED")
        self.assertEqual(record["payload_sha256"], DIGEST)
        self.assertIs(record["physical_authority"], False)
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(record["provenance"], PROVENANCE)

    def test_synthetic_without_a_declared_basis_is_refused(self):
        with self.assertRaisesRegex(ValueError, "must declare its basis"):
            envelope("measurement-stream", "synthetic", IDENTITY, PROVENANCE, DIGEST)

    def test_unavailable_retains_nothing(self):
        with self.assertRaisesRegex(ValueError, "retains nothing"):
            envelope("measurement-stream", "unavailable", IDENTITY, PROVENANCE, DIGEST, count=1)

    def test_class_must_agree_with_execution_mode(self):
        with self.assertRaisesRegex(ValueError, "not admissible for execution mode"):
            envelope("measurement-stream", "live", IDENTITY, PROVENANCE, DIGEST)


class ScopeBoundaryTests(unittest.TestCase):
    def test_physical_operations_are_refused_by_name(self):
        for operation in ("target_actuation", "ecu_write", "calibration_download",
                          "clear_dtc_on_target", "real_vehicle_claim"):
            with self.assertRaises(ValueError) as caught:
                require_not_physical(operation)
            text = str(caught.exception)
            # "by name" is part of the contract, not decoration: the refusal must echo the operation
            # the caller asked for, so a caller cannot be told about some other gate.
            self.assertIn("operation " + operation + " refused", text)
            self.assertIn("outside this mandate", text)
        # ``hardware_qualification`` is the sixth named refusal and is not admitted by accident.
        with self.assertRaisesRegex(ValueError, "outside this mandate"):
            require_not_physical("hardware_qualification")

    def test_data_service_operations_are_admitted(self):
        for operation in ("inspect", "import", "export", "observe", "compare"):
            self.assertEqual(require_not_physical(operation), operation)


if __name__ == "__main__":
    unittest.main()
