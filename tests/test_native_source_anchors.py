# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.pipeline.workflow_test_refs import validate_native_source_anchors


class NativeSourceAnchorTests(unittest.TestCase):
    def test_definition_only_and_no_duplicate_or_unlinked_symbols(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = "src/runtime/core/src/a.c"
            source = root / path
            source.parent.mkdir(parents=True)
            ref = {"path": path, "symbol": "zarc_f", "anchor": "int zarc_f(int n)",
                   "scope": "selected fixture"}
            link = {"source_paths": [path], "native_source_anchors": [ref]}
            source.write_text("int zarc_f(int n) { return n; }\n")
            self.assertEqual(validate_native_source_anchors(root, link), [ref])
            source.write_text("int zarc_f(int n);\n")
            with self.assertRaisesRegex(ValueError, "definition"):
                validate_native_source_anchors(root, link)
            source.write_text("int zarc_f(int n) { return n; }\n")
            link["native_source_anchors"] = [ref, ref]
            with self.assertRaisesRegex(ValueError, "duplicate"):
                validate_native_source_anchors(root, link)
            link["native_source_anchors"] = [ref]
            link["source_paths"] = []
            with self.assertRaisesRegex(ValueError, "outside"):
                validate_native_source_anchors(root, link)

if __name__ == "__main__":
    unittest.main()
