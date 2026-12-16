# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from engineering.tooling.dependencies.report_native_dependency_cycles import graph

class DependencyNativeCycleTests(unittest.TestCase):
    def test_local_cycle_and_unresolved_system_include(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "src").mkdir()
            (root / "src/a.h").write_text('#include "b.h"\n', encoding="utf-8")
            (root / "src/b.h").write_text('#include "a.h"\n#include <stdio.h>\n', encoding="utf-8")
            result = graph(root, ("src",))
            self.assertEqual(result["cycles"], [["src/a.h", "src/b.h"]])
            self.assertEqual(result["unresolved"][0]["include"], "stdio.h")

    def test_relative_scope_and_actual_input_digest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "src").mkdir()
            path = root / "src/a.c"
            path.write_bytes(b"int value;\n")
            first = graph(root, ("src",))
            self.assertEqual(first["source_commit"], "NOT VERIFIED")
            path.write_bytes(b"int other;\n")
            self.assertNotEqual(first["artifact_digest"], graph(root, ("src",))["artifact_digest"])
            with self.assertRaisesRegex(ValueError, "relative"):
                graph(root, ("../outside",))

if __name__ == "__main__":
    unittest.main()
