# SPDX-License-Identifier: Apache-2.0
"""Check tool inventory and the unified command routing without running campaigns."""
import ast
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
        # The public command name may differ from its implementation module.
        # Inventory physical modules, including explicitly registered helpers,
        # rather than assuming command keys are filenames.
        modules = {tool.module.rsplit(".", 1)[-1] for tool in TOOLS.values()}
        helpers = {"generate_implementation_register"}
        self.assertEqual(names, modules | helpers)
        self.assertTrue(helpers.isdisjoint(modules))
        self.assertEqual(TOOLS["generate_implementation_register"].module,
                         "engineering.pipeline.implementation_register_cli")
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
                     "validate_vhl_inventory", "vhl_orchestrator",
                     "check_oaif_consumer_review", "check_oaif_governed_history",
                     "check_oaif_numeric", "oaif_governed_history", "oaif_provider_graph_native"):
            with self.subTest(name=name):
                self.assertEqual(importlib.import_module(TOOLS[name].module).__name__,
                                 TOOLS[name].module)

    def test_no_legacy_imports_or_script_references(self):
        retired_names = set(TOOLS)
        retired_literals = {f"tools.{name}" for name in retired_names}
        retired_literals.update(f"tools/{name}.py" for name in retired_names)
        violations = []
        for directory in ("src", "tests", "simulation", "docs"):
            for path in (ROOT / directory).rglob("*.py"):
                source = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
                for node in ast.walk(source):
                    modules = []
                    if isinstance(node, ast.Import):
                        modules = [alias.name for alias in node.names]
                    elif isinstance(node, ast.ImportFrom) and node.level == 0:
                        modules = [node.module or ""]
                    for module in modules:
                        if module == "tools" or module.startswith("tools.") or module in retired_names:
                            violations.append(f"{path.relative_to(ROOT)}:{node.lineno}: {module}")
                    if isinstance(node, ast.Constant) and isinstance(node.value, str):
                        if node.value in retired_literals:
                            violations.append(f"{path.relative_to(ROOT)}:{node.lineno}: {node.value}")
        self.assertEqual(violations, [], "Legacy tool import or executable path found")

    def test_command_routes_and_exit_code(self):
        with patch.object(cli, "_execute", return_value=7) as execute:
            self.assertEqual(cli.main(["dependencies", "audit", "--help"]), 7)
            execute.assert_called_once_with(
                ["-m", "engineering.tooling.dependencies.dependency_review"], ["--help"])
        with patch.object(cli, "_execute", return_value=3) as execute:
            self.assertEqual(cli.main(["requirements", "verify"]), 3)
            execute.assert_called_once_with([str(ROOT / "docs/verify_requirements_5.py")], [])
        with patch.object(cli, "_execute", return_value=0) as execute:
            self.assertEqual(cli.main(["verification", "check-oaif-consumer-review", "--help"]), 0)
            execute.assert_called_once_with(
                ["-m", "engineering.tooling.verification.check_oaif_consumer_review"], ["--help"])
        with patch.object(cli, "_execute", return_value=0) as execute:
            self.assertEqual(cli.main(["verification", "migration-references", "--help"]), 0)
            execute.assert_called_once_with(
                ["-m", "engineering.tooling.verification.migration_references"], ["--help"])
        with patch.object(cli, "_execute") as execute:
            self.assertEqual(cli.main(["verification", "oaif-governed-history"]), 2)
            self.assertEqual(cli.main(["verification", "oaif-provider-graph-native"]), 2)
            self.assertEqual(cli.main(["verification", "acceptance-verdict"]), 2)
            self.assertEqual(cli.main(["bogus", "run"]), 2)
            execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
