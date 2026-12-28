# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace
import unittest

from engineering.simulation.vss import (
    AUTHORITY, SIGNAL, VSS_5_MAPPING, SignalMapping, admit_schema,
    compare_schema, project_signal, verify_catalog_mapping,
)


class VssMappingTests(unittest.TestCase):
    def setUp(self):
        self.old = VSS_5_MAPPING
        # Synthetic evolution fixture; not a claim about a published VSS release.
        self.new = replace(self.old, catalog_version="synthetic-next", mapping_version="2")
        self.extra = SignalMapping("zarc.bench.level", "Vehicle.Test.Level",
                                   "synthetic-next", "2", "body", "level",
                                   "uint8", "percent", "RECORDED_COMMAND")

    def test_selected_golden_projection(self):
        for value in (False, True):
            result = project_signal({"role": "body", "button": value, "device_uptime_ms": 1},
                                    (self.old,), self.old.stable_id,
                                    catalog_version=self.old.catalog_version,
                                    mapping_version=self.old.mapping_version)
            self.assertIs(result["value"], value)
            self.assertEqual(result["identifier"], SIGNAL)
            self.assertEqual(result["stable_id"], self.old.stable_id)
            self.assertEqual(result["catalog_version"], "5.0")
            self.assertEqual(result["mapping_version"], "1")
            self.assertEqual(result["datatype"], "boolean")
            self.assertIsNone(result["unit"])
            self.assertEqual(result["quality"], self.old.quality)
            self.assertEqual(result["authority"], AUTHORITY)
            self.assertIs(result["reverse_authority"], False)

    def test_compatible_extension_and_unsupported_old_field(self):
        report = admit_schema((self.old,), (self.new, self.extra))
        self.assertTrue(report["compatible"])
        self.assertEqual(report["preserved"], [self.old.stable_id])
        self.assertEqual(report["unsupported_in_previous"], [self.extra.stable_id])
        with self.assertRaises(ValueError):
            project_signal({"role": "body", "level": 1, "device_uptime_ms": 0},
                           (self.old,), self.extra.stable_id,
                           catalog_version="5.0", mapping_version="1")
        result = project_signal({"role": "body", "level": 255, "unit": "percent",
                                 "quality": "RECORDED_COMMAND", "device_uptime_ms": 0},
                                (self.new, self.extra), self.extra.stable_id,
                                catalog_version="synthetic-next", mapping_version="2")
        self.assertEqual((result["value"], result["unit"], result["quality"]),
                         (255, "percent", "RECORDED_COMMAND"))

    def test_refuse_removal_and_semantic_reinterpretation(self):
        report = compare_schema((self.old,), (self.extra,))
        self.assertEqual(report["unsupported_in_candidate"], [self.old.stable_id])
        with self.assertRaises(ValueError):
            admit_schema((self.old,), (self.extra,))
        for changed in (
            replace(self.new, identifier="Vehicle.Test.Renamed"),
            replace(self.new, datatype="uint8"),
            replace(self.new, quality="UNKNOWN"),
            replace(self.new, source_field="other"),
            replace(self.new, source_role="gateway"),
            replace(self.new, signal_kind="sensor"),
        ):
            report = compare_schema((self.old,), (changed,))
            self.assertEqual(report["incompatible"], [self.old.stable_id])
            with self.assertRaises(ValueError):
                admit_schema((self.old,), (changed,))
        with self.assertRaises(ValueError):
            replace(self.new, authority="WRITE")
        with self.assertRaises(ValueError):
            admit_schema((self.old,), (replace(self.old, quality="UNKNOWN"),))

    def test_units_and_bounds_and_revision_refusals(self):
        for item in (
            {"level": -1}, {"level": 256}, {"level": True}, {"level": 1.5},
            {"level": 1, "unit": "km"}, {"level": 1, "quality": "UNKNOWN"},
            {"level": 1, "reverse_authority": True}, {"level": 1, "device_uptime_ms": -1},
        ):
            event = {"role": "body", "device_uptime_ms": 1, **item}
            with self.assertRaises(ValueError):
                project_signal(event, (self.new, self.extra), self.extra.stable_id,
                               catalog_version="synthetic-next", mapping_version="2")
        with self.assertRaises(ValueError):
            project_signal({"role": "body", "button": True, "device_uptime_ms": 1},
                           (self.old,), self.old.stable_id,
                           catalog_version="5.0", mapping_version="2")
        with self.assertRaises(ValueError):
            compare_schema((self.old, self.old), (self.new,))
        with self.assertRaises(ValueError):
            compare_schema((self.old,), (self.old, self.extra))

    def test_catalog_type_unit_and_path(self):
        catalog = {"Vehicle": {"children": {"Test": {"children": {
            "Level": {"type": "actuator", "datatype": "uint8", "unit": "percent"}
        }}}}}
        verify_catalog_mapping(self.extra, catalog)
        for changed in (replace(self.extra, datatype="int32"),
                        replace(self.extra, unit="km"),
                        replace(self.extra, identifier="Vehicle.Test.Missing")):
            with self.assertRaises(ValueError):
                verify_catalog_mapping(changed, catalog)

    def test_unit_change_is_incompatible(self):
        earlier = replace(self.extra, catalog_version="synthetic-old", mapping_version="1")
        changed = replace(self.extra, unit="km")
        with self.assertRaises(ValueError):
            admit_schema((earlier,), (changed,))

class VssFlatCatalogInteroperability(unittest.TestCase):
    def test_selected_flat_catalog_and_projection(self):
        from engineering.simulation.vss import project_flat_catalog, verify_flat_catalog_mapping
        mapping = VSS_5_MAPPING
        catalog = {SIGNAL: {"type": "actuator", "datatype": "boolean"}}
        self.assertEqual(verify_flat_catalog_mapping(mapping, catalog), SIGNAL)
        event = {"role": "body", "button": True, "device_uptime_ms": 42}
        result, = project_flat_catalog(event, (mapping,), catalog,
                                      catalog_version="5.0", mapping_version="1")
        self.assertIs(result["value"], True)
        self.assertFalse(result["reverse_authority"])
        for bad in ({}, {SIGNAL: {"type": "sensor", "datatype": "boolean"}},
                    {SIGNAL: {"type": "actuator", "datatype": "uint8"}}):
            with self.assertRaises(ValueError):
                project_flat_catalog(event, (mapping,), bad,
                                     catalog_version="5.0", mapping_version="1")


if __name__ == "__main__":
    unittest.main()
