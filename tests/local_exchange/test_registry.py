# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.local_exchange.registry import SchemaError, SchemaRegistry


class RegistryTests(unittest.TestCase):
    def test_current_schema_resolves_and_has_digest(self):
        resolved = SchemaRegistry().resolve("zarc.inventory/1.0.0")
        self.assertEqual(resolved.schema["$id"], "zarc.inventory/1.0.0")
        self.assertEqual(len(resolved.sha256), 64)

    def test_incompatible_major_version_is_refused(self):
        with self.assertRaises(SchemaError) as context:
            SchemaRegistry().resolve("zarc.inventory/2.0.0")
        self.assertEqual(context.exception.code, "SCHEMA_INCOMPATIBLE")

    def test_unregistered_minor_and_patch_are_refused(self):
        for version in ("1.1.0", "1.0.1"):
            with self.assertRaises(SchemaError) as context:
                SchemaRegistry().resolve("zarc.inventory/" + version)
            self.assertEqual(context.exception.code, "SCHEMA_UNSUPPORTED")

    def test_unknown_schema_is_refused(self):
        with self.assertRaises(SchemaError) as context:
            SchemaRegistry().resolve("zarc.unknown/1.0.0")
        self.assertEqual(context.exception.code, "SCHEMA_UNKNOWN")


if __name__ == "__main__":
    unittest.main()
