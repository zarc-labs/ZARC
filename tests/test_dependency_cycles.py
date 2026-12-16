# SPDX-License-Identifier: Apache-2.0
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from engineering.tooling.dependencies.report_python_dependency_cycles import graph, components, module_paths, source_identity

class DependencyCycleTests(unittest.TestCase):
    def test_two_module_cycle_and_acyclic_edge(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text("import b\n", encoding="utf-8")
            (root / "b.py").write_text("import a\n", encoding="utf-8")
            (root / "c.py").write_text("import b\n", encoding="utf-8")
            edges = graph(root)
            self.assertEqual(components(edges), [["a", "b"]])
            self.assertEqual(edges["c"], {"b"})

    def test_relative_imports(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg = root / "pkg"
            pkg.mkdir()
            (pkg / "__init__.py").write_text("", encoding="utf-8")
            (pkg / "a.py").write_text("from . import b\n", encoding="utf-8")
            (pkg / "b.py").write_text("from . import a\n", encoding="utf-8")
            self.assertEqual(components(graph(root)), [["pkg.a", "pkg.b"]])

    def test_duplicate_module_refused(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "pkg.py").write_text("", encoding="utf-8")
            (root / "pkg/__init__.py").write_text("", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate resolved module"):
                graph(root)

    def test_snapshot_identity_uses_same_bytes_as_graph(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.py"
            path.write_bytes(b"value = 1\n")
            modules = module_paths(root)
            sources = {name: p.read_bytes() for name, p in modules.items()}
            path.write_bytes(b"value = 2\n")
            self.assertEqual(graph(root, modules, sources), {"a": set()})
            _, _, artifacts = source_identity(root, modules, sources)
            self.assertEqual(artifacts["a"]["sha256"], hashlib.sha256(b"value = 1\n").hexdigest())

if __name__ == "__main__":
    unittest.main()
