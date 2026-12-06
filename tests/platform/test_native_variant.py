import unittest
from engineering.platform.native_variant import resolve_native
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
