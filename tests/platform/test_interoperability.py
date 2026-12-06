import unittest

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


if __name__ == "__main__":
    unittest.main()
