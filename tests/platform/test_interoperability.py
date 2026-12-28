# SPDX-License-Identifier: Apache-2.0
import unittest
import hashlib
import json

from engineering.platform.interoperability import Binding, ECOSYSTEMS, FieldMapping, FixtureAdapter


class InteroperabilityTests(unittest.TestCase):
    def make_adapter(self, ecosystem="AUTOSAR Classic"):
        binding = Binding(ecosystem, "local-1", "fixture", "observer",
                          (FieldMapping("speed", "Vehicle.Speed", "km/h"),))
        adapter = FixtureAdapter(binding)
        adapter.connect(version="local-1", configuration="fixture", authority="observer")
        return adapter

    def observation(self):
        return {"speed": {"value": 20, "unit": "km/h", "quality": "valid"}}

    def read(self, adapter, records=None):
        return adapter.import_observation(self.observation() if records is None else records,
                                          authority="observer", timestamp_ns=42)

    def test_all_ecosystems_use_only_local_contract(self):
        for ecosystem in ECOSYSTEMS:
            with self.subTest(ecosystem=ecosystem):
                adapter = self.make_adapter(ecosystem)
                result = self.read(adapter)
                self.assertEqual(result, self.read(adapter))
                report = result["report"]
                self.assertEqual(report["observations"]["Vehicle.Speed"]["value"], 20)
                self.assertEqual(report["verdicts"]["data_semantics"], "PASS")
                self.assertEqual(report["verdicts"]["binary"], "NOT RUN")
                self.assertEqual(report["aggregate"], "NOT RUN")
                self.assertEqual(report["independent_peer"], "NOT RUN")

    def test_link_loss_recovery_and_version_refusal(self):
        adapter = self.make_adapter()
        adapter.disconnect()
        with self.assertRaises(ValueError):
            self.read(adapter)
        with self.assertRaises(ValueError):
            adapter.connect(version="wrong", configuration="fixture", authority="observer")
        with self.assertRaises(ValueError):
            self.read(adapter)
        adapter.connect(version="local-1", configuration="fixture", authority="observer")
        self.assertEqual(self.read(adapter)["report"]["aggregate"], "NOT RUN")

    def test_authority_and_timestamp_refusal(self):
        adapter = self.make_adapter()
        for authority, stamp in (("other", 42), ("observer", -1), ("observer", True)):
            with self.assertRaises(ValueError):
                adapter.import_observation(self.observation(), authority=authority, timestamp_ns=stamp)

    def test_invalid_units_values_and_required_field(self):
        adapter = self.make_adapter()
        for records in ({}, {"speed": {"value": 3, "unit": "m/s", "quality": "valid"}},
                        {"speed": {"value": float("nan"), "unit": "km/h", "quality": "valid"}},
                        {"speed": {"value": 3, "unit": "km/h", "quality": "invalid"}}):
            with self.assertRaises(ValueError):
                self.read(adapter, records)

    def test_unmapped_field_reports_loss(self):
        records = self.observation()
        records["extra"] = 1
        report = self.read(self.make_adapter(), records)["report"]
        self.assertEqual(report["losses"], [{"field": "extra", "reason": "unmapped"}])
        self.assertEqual(report["aggregate"], "BLOCKED")

    def test_ambiguous_mapping_refused(self):
        with self.assertRaises(ValueError):
            Binding("SOAFEE", "local-1", "fixture", "observer",
                    (FieldMapping("a", "same", "m"), FieldMapping("b", "same", "m")))

    def test_optional_missing_is_explicit(self):
        adapter = FixtureAdapter(Binding("AGL", "local-1", "fixture", "observer",
                                         (FieldMapping("a", "A", "m", False),)))
        adapter.connect(version="local-1", configuration="fixture", authority="observer")
        self.assertEqual(self.read(adapter, {})["report"]["aggregate"], "BLOCKED")


    def dimension_manifest(self):
        def row(verdict, applicability="APPLICABLE"):
            return {"applicability": applicability, "verdict": verdict,
                    "evidence_id": "a" * 64, "reason": "Versioned fixture comparison"}
        return {"schema": "zarc.compatibility-evidence/1", "ecosystem": "AUTOSAR Classic",
                "binding_version": "local-1", "configuration": "fixture",
                "dimensions": {"tooling": row("PASS"), "source": row("PASS"),
                               "binary": row("FAIL"), "target_behavior": row("NOT RUN")}}

    def read_dimensions(self, manifest, records=None, pin=None):
        digest = hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":"),
                                           allow_nan=False).encode("utf-8")).hexdigest()
        return self.make_adapter().import_observation(
            self.observation() if records is None else records,
            authority="observer", timestamp_ns=42, dimension_evidence=manifest,
            evidence_sha256=digest if pin is None else pin)["report"]

    def test_compatible_data_incompatible_runtime_distinct_evidence(self):
        report = self.read_dimensions(self.dimension_manifest())
        self.assertEqual(report["verdicts"], {"data_semantics": "PASS", "tooling": "PASS",
                                             "source": "PASS", "binary": "FAIL",
                                             "target_behavior": "NOT RUN"})
        self.assertEqual(report["aggregate"], "FAIL")
        self.assertEqual(report["dimensions"]["binary"]["evidence_id"], "a" * 64)
        self.assertEqual(report["dimensions"]["binary"]["configuration"], "fixture")
        self.assertEqual(report["dimensions"]["binary"]["origin"], "PINNED SUPPLIED RECORD")
        self.assertEqual(report["independent_peer"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_dimension_aggregate_and_applicability(self):
        manifest = self.dimension_manifest()
        manifest["dimensions"]["binary"]["verdict"] = "PASS"
        self.assertEqual(self.read_dimensions(manifest)["aggregate"], "NOT RUN")
        manifest["dimensions"]["target_behavior"]["verdict"] = "PASS"
        self.assertEqual(self.read_dimensions(manifest)["aggregate"], "PASS")
        records = {**self.observation(), "unmapped": 1}
        self.assertEqual(self.read_dimensions(manifest, records)["aggregate"], "BLOCKED")
        manifest["dimensions"]["target_behavior"].update(
            applicability="NOT_APPLICABLE", verdict="NOT APPLICABLE")
        self.assertEqual(self.read_dimensions(manifest)["aggregate"], "PASS")
        manifest["dimensions"]["target_behavior"].update(
            applicability="UNRESOLVED", verdict="BLOCKED")
        self.assertEqual(self.read_dimensions(manifest)["aggregate"], "BLOCKED")
        del manifest["dimensions"]["target_behavior"]
        self.assertEqual(self.read_dimensions(manifest)["aggregate"], "NOT RUN")

    def test_dimension_evidence_refuses_invalid_scope_identity_and_override(self):
        manifest = self.dimension_manifest()
        with self.assertRaises(ValueError):
            self.read_dimensions(manifest, pin="0" * 64)
        with self.assertRaises(ValueError):
            self.read_dimensions({**manifest, "configuration": "other"})
        manifest["dimensions"]["data_semantics"] = manifest["dimensions"]["binary"]
        with self.assertRaises(ValueError):
            self.read_dimensions(manifest)
        del manifest["dimensions"]["data_semantics"]
        manifest["dimensions"]["binary"].update(applicability="UNRESOLVED", verdict="PASS")
        with self.assertRaises(ValueError):
            self.read_dimensions(manifest)


class AAOSSpeedTests(unittest.TestCase):
    def test_selected_vhal_speed(self):
        from engineering.platform.interoperability import import_aaos_speed
        sample = {"prop": 0x11600207, "areaId": 0, "timestamp": 12345,
                  "status": 0, "value": {"floatValues": [12.5]}}
        self.assertEqual(import_aaos_speed(sample)["speed_m_s"], 12.5)
        self.assertIsNone(import_aaos_speed(dict(sample, status=1, value={"floatValues": []}))["speed_m_s"])
        for bad in (dict(sample, areaId=1), dict(sample, prop=1), dict(sample, status=1),
                    dict(sample, value={"floatValues": [float("nan")]})):
            with self.assertRaises(ValueError):
                import_aaos_speed(bad)


if __name__ == "__main__":
    unittest.main()
