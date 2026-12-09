# SPDX-License-Identifier: MIT
"""Check tool inventory and the unified command routing without running campaigns."""
import importlib
from pathlib import Path
import unittest
from unittest.mock import patch

from engineering import cli
from engineering.tooling.catalog import ALIASES, TOOLS

ROOT = Path(__file__).resolve().parents[1]


class ToolingLayoutTests(unittest.TestCase):
    def test_inventory(self):
        names = {path.stem for path in (ROOT / "src/engineering/tooling").glob("*/*.py")
                 if path.name != "__init__.py"}
        names.update(path.stem for path in (ROOT / "src/engineering/pipeline").glob("*.py")
                     if path.name != "__init__.py")
        self.assertEqual(names, set(TOOLS))
        self.assertEqual(len({tool.module for tool in TOOLS.values()}), len(TOOLS))
        self.assertFalse((ROOT / "tools").exists(), "Standalone tools directory must not return")
        for tool in TOOLS.values():
            path = ROOT / "src" / (tool.module.replace(".", "/") + ".py")
            self.assertTrue(path.is_file(), path)
            self.assertNotIn("Compatibility entry point", path.read_text(encoding="utf-8"))
        for (domain, _), name in ALIASES.items():
            self.assertEqual(TOOLS[name].domain, domain)
            self.assertTrue(TOOLS[name].executable)

    def test_current_ci_modules_import(self):
        for name in ("dependency_review", "collect_vhl_evidence", "verify_binary_identity",
                     "generate_build_manifest", "trace_vhl_verification",
                     "validate_vhl_inventory", "vhl_orchestrator"):
            with self.subTest(name=name):
                self.assertEqual(importlib.import_module(TOOLS[name].module).__name__,
                                 TOOLS[name].module)

    def test_command_routes_and_exit_code(self):
        with patch.object(cli, "_execute", return_value=7) as execute:
            self.assertEqual(cli.main(["dependencies", "audit", "--help"]), 7)
            execute.assert_called_once_with(
                ["-m", "engineering.tooling.dependencies.dependency_review"], ["--help"])
        with patch.object(cli, "_execute", return_value=3) as execute:
            self.assertEqual(cli.main(["requirements", "verify"]), 3)
            execute.assert_called_once_with([str(ROOT / "docs/verify_requirements_5.py")], [])
        with patch.object(cli, "_execute") as execute:
            self.assertEqual(cli.main(["verification", "acceptance-verdict"]), 2)
            self.assertEqual(cli.main(["bogus", "run"]), 2)
            execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
