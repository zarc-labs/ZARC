# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.platform.variant_resolution import LAYERS, SCHEMA, resolve_variant


def fixture():
    layers = {name: {"revision": "r1", "fields": {}} for name in LAYERS}
    layers["features"]["fields"] = {"logging": True}
    layers["calibration"]["fields"] = {"gain": 1.25}
    layers["product_policy"]["fields"] = {"limit": 30}
    layers["board_wiring"]["fields"] = {"pin": 4}
    layers["kconfig"]["fields"] = {"logging": True}
    layers["devicetree"]["fields"] = {"pin": 4}
    return {"schema": SCHEMA, "variant": "a", "layers": layers}


class VariantResolutionTests(unittest.TestCase):
    def test_deterministic_order_and_copy(self):
        a = fixture()
        b = {"layers": dict(reversed(list(a["layers"].items()))), "variant": "a", "schema": SCHEMA}
        result = resolve_variant(a)
        self.assertEqual(result, resolve_variant(b))
        result["selections"]["pin"] = 99
        self.assertEqual(resolve_variant(a)["selections"]["pin"], 4)
        self.assertEqual(result["native_build"], "NOT RUN")

    def test_policy_independent_of_board(self):
        a = fixture()
        b = copy.deepcopy(a)
        b["variant"] = "b"
        b["layers"]["product_policy"]["fields"]["limit"] = 50
        first, second = resolve_variant(a), resolve_variant(b)
        self.assertEqual(first["layer_sha256"]["board_wiring"], second["layer_sha256"]["board_wiring"])
        self.assertEqual({k for k in first["selections"] if first["selections"][k] != second["selections"][k]}, {"limit"})
        self.assertNotEqual(first["resolved_sha256"], second["resolved_sha256"])
        b["layers"]["product_policy"]["fields"]["pin"] = 4
        with self.assertRaisesRegex(ValueError, "board_wiring.pin.*ownership conflict"):
            resolve_variant(b)

    def test_revision_and_native_conflicts(self):
        a = fixture()
        b = copy.deepcopy(a)
        b["layers"]["features"]["revision"] = "r2"
        first, second = resolve_variant(a), resolve_variant(b)
        self.assertNotEqual(first["input_sha256"], second["input_sha256"])
        self.assertEqual(first["resolved_sha256"], second["resolved_sha256"])
        for layer, key, value in (("kconfig", "logging", 1), ("devicetree", "pin", 5), ("kconfig", "unknown", 1)):
            with self.subTest(layer=layer, key=key):
                b = copy.deepcopy(a)
                b["layers"][layer]["fields"][key] = value
                with self.assertRaisesRegex(ValueError, layer + "." + key):
                    resolve_variant(b)

    def test_invalid_shapes_and_bounds(self):
        for value in (None, float("nan"), float("inf"), 2**63, [], "\n", "x" * 257):
            with self.subTest(value=value):
                a = fixture()
                a["layers"]["calibration"]["fields"]["gain"] = value
                with self.assertRaisesRegex(ValueError, "calibration.gain"):
                    resolve_variant(a)
        for key, value in (("schema", "future"), ("variant", "bad name"), ("layers", {})):
            a = fixture()
            a[key] = value
            with self.assertRaisesRegex(ValueError, key):
                resolve_variant(a)
        a = fixture()
        a["layers"]["features"]["fields"] = {f"f{i}": i for i in range(129)}
        with self.assertRaisesRegex(ValueError, "features.fields"):
            resolve_variant(a)

    def test_additional_unknown_fields_refused(self):
        a = fixture()
        a["layers"]["features"]["ignored"] = True
        with self.assertRaisesRegex(ValueError, "features"):
            resolve_variant(a)
        a = fixture()
        a["extra"] = True
        with self.assertRaisesRegex(ValueError, "input"):
            resolve_variant(a)

if __name__ == "__main__":
    unittest.main()
