# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import hashlib
import unittest
from engineering.platform.native_variant import (
    generate_devicetree_overlay, generate_kconfig_fragment, resolve_native)
from engineering.platform.variant_resolution import LAYERS, SCHEMA


class NativeVariantTests(unittest.TestCase):
    def setUp(self):
        layers = {name: {"revision": "r1", "fields": {}} for name in LAYERS}
        layers["features"]["fields"] = {"log": True, "debug": False, "label": "demo"}
        layers["board_wiring"]["fields"] = {"pin": 4}
        layers["kconfig"]["fields"] = dict(layers["features"]["fields"])
        layers["devicetree"]["fields"] = {"pin": 4}
        self.document = {"schema": SCHEMA, "variant": "a", "layers": layers}
        self.kwargs = {"dot_config": b'CONFIG_LOG=y\n# CONFIG_DEBUG is not set\nCONFIG_LABEL="demo"\n',
                       "devicetree_header": b'#define DT_N_S_gpio_P_pin 0x4\n',
                       "kconfig_allocation": {"log": "CONFIG_LOG", "debug": "CONFIG_DEBUG", "label": "CONFIG_LABEL"},
                       "devicetree_allocation": {"pin": "DT_N_S_gpio_P_pin"}}

    def check(self, **kwargs):
        return resolve_native(self.document, **(self.kwargs | kwargs))

    def test_selected_configuration_matches(self):
        result = self.check()
        self.assertEqual(result, self.check())
        self.assertEqual(result["selected_native_match"], "PASS")
        self.assertEqual(result["resolved"]["selections"]["pin"], 4)
        self.assertEqual(result["build_provenance"], "NOT RUN")

    def test_conflicting_native_artifacts(self):
        with self.assertRaisesRegex(ValueError, "devicetree.pin"):
            self.check(devicetree_header=b'#define DT_N_S_gpio_P_pin 5\n')
        with self.assertRaisesRegex(ValueError, "kconfig.log"):
            self.check(dot_config=self.kwargs["dot_config"].replace(b'CONFIG_LOG=y', b'CONFIG_LOG=n'))

    def test_missing_duplicate_and_expression(self):
        for header in (b'#define DT_OTHER 4\n', b'#define DT_N_S_gpio_P_pin (4)\n', self.kwargs["devicetree_header"] * 2):
            with self.subTest(header=header), self.assertRaises(ValueError):
                self.check(devicetree_header=header)
        with self.assertRaises(ValueError):
            self.check(dot_config=b'\xff')

    def test_allocation_cannot_drop_declared_fields(self):
        with self.assertRaisesRegex(ValueError, "allocation differs"):
            self.check(kconfig_allocation={"log": "CONFIG_LOG"})
        with self.assertRaisesRegex(ValueError, "duplicate native allocation"):
            self.check(kconfig_allocation={"log": "CONFIG_LOG", "debug": "CONFIG_LOG"})


    def test_generated_fragment_matches_selected_observations(self):
        allocation = self.kwargs["kconfig_allocation"]
        result = generate_kconfig_fragment(self.document, allocation=allocation)
        self.assertEqual(result["fragment"],
                         b'# CONFIG_DEBUG is not set\nCONFIG_LABEL="demo"\nCONFIG_LOG=y\n')
        self.assertEqual(result["manifest"]["fragment_sha256"],
                         hashlib.sha256(result["fragment"]).hexdigest())
        self.assertEqual(result["manifest"]["native_build"], "NOT RUN")
        self.assertEqual(result["manifest"]["acceptance"], "NOT RUN")
        self.assertEqual(self.check(dot_config=result["fragment"])["selected_native_match"], "PASS")
        self.assertEqual(result, generate_kconfig_fragment(
            self.document, allocation=dict(reversed(list(allocation.items())))))

    def test_generated_variants_differ_only_in_allocated_selection(self):
        allocation = self.kwargs["kconfig_allocation"]
        first = generate_kconfig_fragment(self.document, allocation=allocation)
        second = deepcopy(self.document)
        second["variant"] = "b"
        for layer in ("features", "kconfig"):
            second["layers"][layer]["fields"]["log"] = False
        result = generate_kconfig_fragment(second, allocation=allocation)
        self.assertEqual(result["fragment"], first["fragment"].replace(
            b"CONFIG_LOG=y", b"# CONFIG_LOG is not set"))
        self.assertNotEqual(first["manifest"]["resolved_sha256"], result["manifest"]["resolved_sha256"])

    def test_generated_fragment_rejects_bad_allocation_and_scalar(self):
        valid = self.kwargs["kconfig_allocation"]
        for allocation in ({"log": "CONFIG_LOG"}, {**valid, "debug": "CONFIG_LOG"},
                           {**valid, "log": "CONFIG_LOG\nCONFIG_OTHER"}):
            with self.subTest(allocation=allocation), self.assertRaises(ValueError):
                generate_kconfig_fragment(self.document, allocation=allocation)
        bad = deepcopy(self.document)
        for layer in ("features", "kconfig"):
            bad["layers"][layer]["fields"]["log"] = 1.25
        with self.assertRaisesRegex(ValueError, "kconfig.log"):
            generate_kconfig_fragment(bad, allocation=valid)

    def test_generated_integer_string_and_empty_selection(self):
        doc = deepcopy(self.document)
        for layer in ("features", "kconfig"):
            doc["layers"][layer]["fields"] = {"number": -23, "text": 'a"b\\c'}
        result = generate_kconfig_fragment(doc, allocation={"text": "CONFIG_TEXT", "number": "CONFIG_NUMBER"})
        self.assertEqual(result["fragment"], b'CONFIG_NUMBER=-23\nCONFIG_TEXT="a\\"b\\\\c"\n')
        doc["layers"]["kconfig"]["fields"] = {}
        result = generate_kconfig_fragment(doc, allocation={})
        self.assertEqual(result["fragment"], b"")
        self.assertEqual(result["manifest"]["fragment_sha256"], hashlib.sha256(b"").hexdigest())


    def test_selected_overlay_is_deterministic_and_pinned(self):
        doc = deepcopy(self.document)
        for layer in ("board_wiring", "devicetree"):
            doc["layers"][layer]["fields"] = {"pin": 4, "label": 'a"b\\c'}
        # Label already belongs to the feature layer in the original fixture.
        for layer in ("features", "kconfig"):
            del doc["layers"][layer]["fields"]["label"]
        allocation = {"pin": {"node": "fixture", "property": "pin"},
                      "label": {"node": "fixture", "property": "label"}}
        result = generate_devicetree_overlay(doc, allocation=allocation)
        expected = b'&fixture {\n    label = "a\\"b\\\\c";\n    pin = <4>;\n};\n'
        self.assertEqual(result["overlay"], expected)
        self.assertEqual(result, generate_devicetree_overlay(
            doc, allocation=dict(reversed(list(allocation.items())))))
        self.assertEqual(result["manifest"]["overlay_sha256"], hashlib.sha256(expected).hexdigest())
        self.assertEqual(result["manifest"]["native_build"], "NOT RUN")
        self.assertEqual(result["manifest"]["acceptance"], "NOT RUN")

    def test_overlay_rejects_unsupported_and_ambiguous_allocations(self):
        for target in ({"node": "bad label", "property": "pin"},
                       {"node": "fixture", "property": "pin;"},
                       {"node": "fixture", "property": "pin", "extra": 1}):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "devicetree.pin"):
                generate_devicetree_overlay(self.document, allocation={"pin": target})
        with self.assertRaises(ValueError):
            generate_devicetree_overlay(self.document, allocation={})
        for value in (True, -1, 2**32, 1.25):
            doc = deepcopy(self.document)
            for layer in ("board_wiring", "devicetree"):
                doc["layers"][layer]["fields"]["pin"] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "devicetree.pin"):
                generate_devicetree_overlay(doc, allocation={"pin": {"node": "fixture", "property": "pin"}})
        doc = deepcopy(self.document)
        for layer in ("board_wiring", "devicetree"):
            doc["layers"][layer]["fields"]["other"] = 5
        target = {"node": "fixture", "property": "pin"}
        with self.assertRaisesRegex(ValueError, "duplicate target"):
            generate_devicetree_overlay(doc, allocation={"pin": target, "other": target})

    def test_empty_native_selections_are_explicit_not_missing_artifacts(self):
        doc = deepcopy(self.document)
        doc["layers"]["devicetree"]["fields"] = {}
        result = generate_devicetree_overlay(doc, allocation={})
        self.assertEqual(result["overlay"], b"")
        kwargs = self.kwargs | {"devicetree_allocation": {}}
        review = resolve_native(doc, **kwargs)
        self.assertEqual(review["allocations"]["devicetree"], {})
        self.assertEqual(review["build_provenance"], "NOT RUN")
        with self.assertRaisesRegex(ValueError, "artifact size"):
            resolve_native(doc, **(kwargs | {"devicetree_header": b""}))
        with self.assertRaisesRegex(ValueError, "allocation differs"):
            resolve_native(self.document, **kwargs)

if __name__ == "__main__":
    unittest.main()
