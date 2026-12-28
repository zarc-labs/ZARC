# SPDX-License-Identifier: Apache-2.0
"""Calibration dataset import/export/snapshot comparison (Z-WP11 data services).

Dataset, scalar, change, snapshot and comparison shapes are quoted from ZARC-Studio main
``b60e3241d`` ``lab/calibration-datasets.mjs``: dataset keys at ``:27``, scalar keys at ``:22``,
change keys at ``:41``, snapshot keys at ``:44``, the comparison interpretation
``"Exact value comparison; no interpolation or tolerance applied"`` at ``:143``, the bounds
``MAX_FILE=4000000, MAX_SNAPSHOTS=64, MAX_CHANGES=1024, MAX_PARAMETERS=256`` at ``:19`` and the
"unit of the parameter definition is authoritative; a caller may not retype it" rule at ``:61-62``.

The device-side record shape is the repository's own, from
``src/engineering/services/calibration_records.py:76-77``: exactly
``schema, identity, policy_sha256, schema_version, revision, provenance_sha256, values`` with field
types ``INT32``/``BOOL`` and an integer ceiling of ``(1 << 31) - 1`` at ``:12``.
"""
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.services.calibration_datasets import (DATASET_SCHEMA, MAX_FILE,
                                                       compare_datasets, create_dataset,
                                                       dataset_fidelity, export_dataset,
                                                       import_dataset, restore_dataset,
                                                       snapshot_dataset, to_zarc_record,
                                                       validate_dataset)

PARAM = {"id": "tbl.load", "kind": "scalar", "label": "Injection load", "unit": "percent",
         "min": 0, "max": 120, "value": 80}
OTHER = {"id": "tbl.limit", "kind": "scalar", "label": "Speed limit", "unit": "1/min",
         "min": 0, "max": 8000, "value": 4500}
MAP = {"id": "map.torque", "kind": "map1d", "label": "Torque curve", "unit": "Nm", "min": 0,
       "max": 400, "values": [10, 20, 30],
       "axes": [{"name": "rpm", "unit": "1/min", "points": [1000, 2000, 3000]}]}
RECORD_FIELDS = {"schema", "identity", "policy_sha256", "schema_version", "revision",
                 "provenance_sha256", "values"}


def dataset(**overrides):
    base = {"schema": DATASET_SCHEMA, "datasetId": "ds.p01", "version": 1, "label": "Bench set",
            "parameters": [dict(PARAM), dict(OTHER)], "maps": [dict(MAP)], "changes": [],
            "snapshots": []}
    return {**base, **overrides}


class ShapeTests(unittest.TestCase):
    def test_created_dataset_carries_the_frontend_key_set(self):
        created = create_dataset("ds.p01", "Bench set", [dict(PARAM)], [dict(MAP)])
        self.assertEqual(set(created), {"schema", "datasetId", "version", "label", "parameters",
                                        "maps", "changes", "snapshots"})
        self.assertEqual(created["version"], 1)
        self.assertEqual(validate_dataset(created)["parameters"][0]["unit"], "percent")

    def test_extra_keys_are_refused_not_ignored(self):
        broken = dataset()
        broken["sourceOfTruth"] = "hidden"
        with self.assertRaises(ValueError):
            validate_dataset(broken)

    def test_a_fractional_value_for_an_integer_allocation_is_refused_not_truncated(self):
        with self.assertRaisesRegex(ValueError, "refused rather than truncated"):
            validate_dataset(dataset(parameters=[dict(PARAM, value=80.5)]))

    def test_range_is_enforced_and_names_the_declared_unit(self):
        with self.assertRaisesRegex(ValueError, "outside the declared range for unit percent"):
            validate_dataset(dataset(parameters=[dict(PARAM, value=121)]))

    def test_unit_text_is_mandatory(self):
        with self.assertRaisesRegex(ValueError, "never inferred from spelling"):
            validate_dataset(dataset(parameters=[dict(PARAM, unit="")]))

    def test_map_values_must_stay_inside_the_declared_range(self):
        with self.assertRaises(ValueError):
            validate_dataset(dataset(maps=[dict(MAP, values=[0, 500])]))

    def test_duplicate_parameter_identity_is_refused(self):
        with self.assertRaisesRegex(ValueError, "duplicate calibration parameter id"):
            validate_dataset(dataset(parameters=[dict(PARAM), dict(PARAM)]))

    def test_inventories_are_bounded(self):
        self.assertEqual(MAX_FILE, 4000000)
        with self.assertRaises(ValueError):
            validate_dataset(dataset(parameters=[dict(PARAM, id="p" + str(index))
                                                  for index in range(257)]))


class TransferTests(unittest.TestCase):
    def test_export_import_round_trip_is_exact_and_digest_pinned(self):
        original = validate_dataset(dataset())
        text = export_dataset(original)
        restored, digest = import_dataset(text)
        self.assertEqual(restored, original)
        self.assertEqual(digest, sha256_object(original))
        self.assertEqual(import_dataset(text, expected_sha256=digest)[0], original)

    def test_a_wrong_pin_refuses_the_import(self):
        text = export_dataset(dataset())
        with self.assertRaisesRegex(ValueError, "pinned fingerprint"):
            import_dataset(text, expected_sha256="0" * 64)

    def test_oversized_or_malformed_input_is_refused(self):
        with self.assertRaises(ValueError):
            import_dataset("{not json")
        with self.assertRaises(ValueError):
            import_dataset("[" + "1" * (MAX_FILE + 1) + "]")

    def test_a_target_operation_refuses_before_the_dataset_is_read(self):
        with self.assertRaisesRegex(ValueError, "outside this mandate"):
            import_dataset(export_dataset(dataset()), operation="calibration_download")


class SnapshotTests(unittest.TestCase):
    def test_snapshot_and_restore_are_exact_and_never_rewrite_history(self):
        original = validate_dataset(dataset())
        stored = snapshot_dataset(original, label="before edit", actor="engineer.a",
                                 role="engineer", time_ms=1000)
        edited = validate_dataset(dataset(parameters=[dict(PARAM, value=90), dict(OTHER)]))
        edited["snapshots"] = stored["snapshots"]
        edited["changes"] = stored["changes"] + [{"changeId": "change-0", "parameterId": "tbl.load",
                                                 "from": 80, "to": 90, "actor": "engineer.a",
                                                 "role": "engineer", "timeMs": 1100,
                                                 "note": "bench sweep"}]
        edited["version"] = 2
        restored = restore_dataset(edited, 1, actor="engineer.a", role="engineer", time_ms=1200)
        self.assertEqual(restored["parameters"], original["parameters"])
        self.assertEqual(restored["version"], 3)
        self.assertEqual(len(restored["snapshots"]), 1)
        self.assertEqual(restored["snapshots"][0]["parameters"], original["parameters"])
        last = restored["changes"][-1]
        self.assertEqual((last["parameterId"], last["timeMs"]), ("*", 1200))
        self.assertIn("restored snapshot version 1", last["note"])

    def test_unknown_snapshot_version_is_refused(self):
        with self.assertRaisesRegex(ValueError, "unknown snapshot version"):
            restore_dataset(snapshot_dataset(validate_dataset(dataset()), label="x",
                                             actor="engineer.a", role="engineer", time_ms=1),
                            7, actor="engineer.a", role="engineer", time_ms=2)

    def test_change_records_need_a_known_parameter_and_a_declared_clock(self):
        broken = dataset(changes=[{"changeId": "c0", "parameterId": "nope", "from": 1, "to": 2,
                                  "actor": "a", "role": "engineer", "timeMs": 5, "note": "n"}])
        with self.assertRaisesRegex(ValueError, "undeclared parameter"):
            validate_dataset(broken)
        broken["changes"][0]["parameterId"] = "tbl.load"
        broken["changes"][0]["timeMs"] = -1
        with self.assertRaisesRegex(ValueError, "caller-declared clock"):
            validate_dataset(broken)


class ComparisonTests(unittest.TestCase):
    def test_known_difference_yields_the_expected_row_and_interpretation(self):
        left = validate_dataset(dataset())
        right = validate_dataset(dataset(parameters=[dict(PARAM, value=81), dict(OTHER)]))
        right["version"] = 2
        result = compare_datasets(left, right)
        self.assertEqual(result["schema"], "zarc-studio.calibration-dataset-comparison/1")
        self.assertEqual(result["datasetId"], "ds.p01")
        self.assertEqual((result["leftVersion"], result["rightVersion"]), (1, 2))
        self.assertEqual([row["parameterId"] for row in result["rows"]], ["tbl.load"])
        self.assertEqual((result["rows"][0]["left"]["value"], result["rows"][0]["right"]["value"]),
                         (80, 81))
        self.assertEqual(result["interpretation"],
                         "Exact value comparison; no interpolation or tolerance applied")
        self.assertIs(result["physical_authority"], False)
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_identical_datasets_compare_to_no_rows(self):
        self.assertEqual(compare_datasets(dataset(), dataset())["rows"], [])

    def test_a_parameter_present_on_one_side_only_is_refused(self):
        right = validate_dataset(dataset(parameters=[dict(PARAM)]))
        with self.assertRaisesRegex(ValueError, "present on one side only"):
            compare_datasets(validate_dataset(dataset()), right)

    def test_renaming_a_unit_is_a_definition_change_not_a_value_change(self):
        right = dataset(parameters=[dict(PARAM, unit="pct"), dict(OTHER)])
        with self.assertRaisesRegex(ValueError, "unit declaration differs"):
            compare_datasets(validate_dataset(dataset()), validate_dataset(right))

    def test_different_dataset_identities_cannot_be_compared(self):
        with self.assertRaisesRegex(ValueError, "incompatible dataset identity"):
            compare_datasets(dataset(), dataset(datasetId="ds.other"))

    def test_ranges_must_agree_for_a_comparison_to_mean_anything(self):
        right = dataset(parameters=[dict(PARAM, max=110), dict(OTHER)])
        with self.assertRaisesRegex(ValueError, "declared range differs"):
            compare_datasets(validate_dataset(dataset()), validate_dataset(right))


class FidelityAndProjectionTests(unittest.TestCase):
    def test_fidelity_states_precision_and_that_nothing_was_inferred(self):
        report = dataset_fidelity(validate_dataset(dataset()))
        self.assertEqual(report["schema"], "zarc.measurement-calibration-fidelity/1")
        self.assertIs(report["unit_equivalence_inferred"], False)
        row = report["parameters"][0]
        self.assertEqual((row["unit"], row["value_type"], row["integer_preserved"]),
                         ("percent", "integer", True))
        self.assertIs(row["within_int32_allocation"], True)
        self.assertIs(row["within_frontend_safe_integer"], True)
        self.assertIs(row["missing_is_zero"], False)

    def test_projection_onto_the_device_record_shape_keeps_integers(self):
        result = to_zarc_record(validate_dataset(dataset()), identity="p01.cal",
                                schema_version="1", revision=1, policy_sha256="b" * 64,
                                provenance_sha256="c" * 64)
        record = result["record"]
        self.assertEqual(set(record), RECORD_FIELDS)
        self.assertEqual(record["schema"], "zarc.calibration-record/1")
        self.assertEqual(record["values"], {"tbl.load": 80, "tbl.limit": 4500})
        self.assertEqual(result["units"]["tbl.load"], "percent")
        self.assertEqual(result["units"]["tbl.limit"], "1/min")
        self.assertEqual(result["record_sha256"], sha256_object(record))
        self.assertEqual(result["refused"], [])
        self.assertEqual(result["activation"], "NOT_PERFORMED")
        self.assertIs(result["physical_authority"], False)

    def test_a_value_outside_the_int32_allocation_is_reported_not_clamped(self):
        wide = dataset(parameters=[dict(PARAM, value=3000000000, min=0, max=4000000000),
                                   dict(OTHER)])
        result = to_zarc_record(validate_dataset(wide), identity="p01.cal", schema_version="1",
                               revision=1, policy_sha256="b" * 64, provenance_sha256="c" * 64)
        self.assertEqual(result["record"]["values"], {"tbl.limit": 4500})
        self.assertEqual([row["id"] for row in result["refused"]], ["tbl.load"])
        self.assertIn("INT32", result["refused"][0]["reason"])

    def test_projection_refuses_a_download_operation(self):
        with self.assertRaisesRegex(ValueError, "outside this mandate"):
            to_zarc_record(validate_dataset(dataset()), identity="p01.cal", schema_version="1",
                           revision=1, policy_sha256="b" * 64, provenance_sha256="c" * 64,
                           operation="calibration_download")



class A2lMeasurementTests(unittest.TestCase):
    def test_selected_measurement_and_refusals(self):
        import hashlib
        from engineering.services.calibration_datasets import import_a2l_measurements
        raw = b'''ASAP2_VERSION 1 71
/begin PROJECT Bench "Bench" 
/begin MODULE ECU "Synthetic ECU"
/begin MEASUREMENT Speed "Speed" UWORD NO_COMPU_METHOD 0 0 0 400
 ECU_ADDRESS 0x1234
/end MEASUREMENT
/end MODULE
/end PROJECT'''
        def parse(data):
            return import_a2l_measurements(data, expected_sha256=hashlib.sha256(data).hexdigest())
        report = parse(raw)
        self.assertEqual(report['measurements'][0]['address'], 0x1234)
        self.assertEqual(report['measurements'][0]['upper'], 400)
        self.assertEqual(report['target_access'], 'NOT RUN')
        for bad in (raw.replace(b'UWORD', b'UBYTE'), raw.replace(b'NO_COMPU_METHOD', b'Other'),
                    raw + b' unexpected', raw.replace(b'ECU_ADDRESS', b'IF_DATA')):
            with self.assertRaises(ValueError):
                parse(bad)
        with self.assertRaises(ValueError):
            import_a2l_measurements(raw, expected_sha256='0' * 64)


if __name__ == "__main__":
    unittest.main()
