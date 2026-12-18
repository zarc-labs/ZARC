# SPDX-License-Identifier: Apache-2.0
"""Inventory the modules that can be run but are not supported commands.

`src/engineering` holds far more than the catalogued tools. Most of it is
libraries with no entry point, which is fine. The part that needs a rule is the
modules that *do* carry `if __name__ == "__main__":` but appear in no catalog:
they are runnable, exercised by tests or by a workflow, and invisible to
`zarc`. Hand-writing catalog entries for them would be noise; leaving them
unlisted means nobody can tell a supported command from an internal script.

The chosen boundary is a completeness gate over a reviewed exclusion register:
`src/engineering/tooling/quality/uncatalogued-modules.json`. Every guarded
module is either catalogued or named there with a reason and the test files that
reference it. This file proves the register is currently complete, that it stays
honest about its evidence, and that the gate fails closed instead of passing when
the tree moves.
"""
from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from engineering.tooling.catalog import TOOLS, Tool
from engineering.tooling.quality import check_tooling_surface as gate

ROOT = Path(__file__).resolve().parents[1]
REGISTER_PATH = ROOT / gate.REGISTER_REL
DOC_PATH = ROOT / "docs" / "guides" / "python-tooling.md"

# The boundary sections a reader needs in order to tell a supported command from
# an internal script. Named here so the documentation cannot quietly lose one.
REQUIRED_DOC_HEADINGS = (
    "## Canonical locations",
    "## Supported entry points and internal scripts",
    "## Installed surface",
    "## Coverage measurement",
    "## Static quality tooling",
)


class CensusTests(unittest.TestCase):
    """The measured shape of the surface, asserted rather than narrated."""

    def setUp(self):
        self.census = gate.summary(ROOT)
        self.guarded = gate.scan_guarded(ROOT)
        self.catalogued = {tool.module for tool in TOOLS.values()}
        self.register = gate.load_register(REGISTER_PATH)

    def test_every_guarded_module_is_catalogued_or_registered(self):
        unaccounted = [name for name in self.guarded
                       if name not in self.catalogued and name not in self.register]
        self.assertEqual(unaccounted, [],
                         "guarded modules with neither a catalog entry nor an exclusion: "
                         + ", ".join(unaccounted))

    def test_register_covers_exactly_the_uncatalogued_guarded_modules(self):
        # Both directions: a register entry the tree no longer needs is as wrong
        # as a missing one, because the file is the reviewed claim.
        expected = {name for name in self.guarded if name not in self.catalogued}
        self.assertEqual(set(self.register), expected)

    def test_census_is_internally_consistent(self):
        self.assertEqual(self.census["guarded_modules"], len(self.guarded))
        self.assertEqual(self.census["exclusion_register_entries"], len(self.register))
        self.assertEqual(
            self.census["guarded_modules"],
            self.census["guarded_and_catalogued"] + self.census["exclusion_register_entries"],
            "the guard census, the catalog and the register do not add up")
        self.assertEqual(self.census["catalog_entries"], len(TOOLS))
        self.assertGreater(self.census["exclusion_register_entries"], 0,
                           "an empty register means the gate is measuring nothing")

    def test_registered_module_names_resolve_to_real_files(self):
        for name in sorted(self.register):
            path = ROOT / "src" / Path(*name.split(".")).with_suffix(".py")
            self.assertTrue(path.is_file(), f"{name} resolves to no file: {path}")


class RegisterIntegrityTests(unittest.TestCase):
    """Each entry carries a reason and evidence that still exists."""

    def setUp(self):
        self.document = json.loads(REGISTER_PATH.read_text(encoding="utf-8"))
        self.register = gate.load_register(REGISTER_PATH)
        self.test_index = gate.build_reference_index(ROOT, gate.TESTS_DIR, (".py",))

    def test_schema_and_policy_are_stated(self):
        self.assertEqual(self.document["schema"], gate.SCHEMA)
        self.assertTrue(str(self.document.get("policy", "")).strip(),
                        "the register must state what being listed means")

    def test_no_duplicate_and_no_unexplained_entries(self):
        modules = [entry["module"] for entry in self.document["entries"]]
        self.assertEqual(len(modules), len(set(modules)), "a module is listed twice")
        for name, entry in sorted(self.register.items()):
            with self.subTest(module=name):
                self.assertTrue(str(entry.get("reason", "")).strip())
                self.assertIsInstance(entry.get("exercised_by"), list)
                self.assertTrue(entry["exercised_by"], "exercised_by must not be empty")
                self.assertIsInstance(entry.get("invoked_by"), list)

    def test_claimed_evidence_still_names_the_module(self):
        # The honesty rule: a claimed test either really references the module or
        # the entry is wrong. ["NONE"] is an allowed and verified answer, not a
        # placeholder - it is asserted against the live scan below.
        guarded = set(gate.scan_guarded(ROOT))
        catalogued = {tool.module for tool in TOOLS.values()}
        for name, entry in sorted(self.register.items()):
            self.assertIn(name, guarded)
            self.assertNotIn(name, catalogued)
            claimed = entry["exercised_by"]
            live = set(gate.referencing_files(ROOT, gate.TESTS_DIR, name, (".py",),
                                              self.test_index))
            for test in claimed:
                with self.subTest(module=name, test=test):
                    if claimed == ["NONE"]:
                        self.assertEqual(live, set(),
                                         f"{name} is now referenced by {sorted(live)}; the "
                                         "register still says NONE")
                        continue
                    self.assertTrue((ROOT / test).is_file(), f"missing evidence file {test}")
                    self.assertIn(test, live,
                                  f"{test} no longer names {name}; the register is guessing")

    def test_register_is_sorted_for_reviewable_diffs(self):
        modules = [entry["module"] for entry in self.document["entries"]]
        self.assertEqual(modules, sorted(modules))


class GateFailClosedTests(unittest.TestCase):
    """The gate detects divergence instead of blessing it."""

    def _fixture(self, root: Path) -> Path:
        package = root / "src" / "engineering" / "tooling" / "demo"
        package.mkdir(parents=True)
        (package / "guarded.py").write_text('if __name__ == "__main__":\n    pass\n',
                                            encoding="utf-8")
        (package / "plain.py").write_text("VALUE = 1\n", encoding="utf-8")
        (package / "orphan.py").write_text('if __name__ == "__main__":\n    raise SystemExit(0)\n',
                                           encoding="utf-8")
        register = root / gate.REGISTER_REL
        register.parent.mkdir(parents=True, exist_ok=True)
        return register

    def test_reports_missing_catalog_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            register = root / gate.REGISTER_REL
            register.write_text(json.dumps({"schema": gate.SCHEMA, "entries": []}),
                                encoding="utf-8")
            tools = {"ghost": TOOLS["verify_architecture"]}
            with patch.object(gate, "TOOLS", tools):
                kinds = {finding["kind"] for finding in gate.build_findings(root, register)}
            self.assertIn("catalog-target-missing", kinds)

    def test_reports_flag_and_guard_divergence_in_both_directions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            register = root / gate.REGISTER_REL
            register.write_text(json.dumps({"schema": gate.SCHEMA, "entries": [
                {"module": "engineering.tooling.demo.ghost", "reason": "removed module",
                 "exercised_by": ["NONE"]},
                {"module": "engineering.tooling.demo.guarded", "reason": "double listed",
                 "exercised_by": ["NONE"]},
            ]}), encoding="utf-8")
            tools = {
                "guarded": Tool("quality", "engineering.tooling.demo.guarded", False),
                "plain": Tool("quality", "engineering.tooling.demo.plain", True),
            }
            with patch.object(gate, "TOOLS", tools):
                kinds = {finding["kind"] for finding in gate.build_findings(root, register)}
            for expected in ("guard-without-flag", "flag-without-guard", "unregistered-guard",
                             "stale-exclusion", "exclusion-now-catalogued"):
                self.assertIn(expected, kinds)

    def test_reports_unreasoned_and_stale_evidence_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            (root / "tests").mkdir()
            (root / "tests" / "test_other.py").write_text("VALUE = 1\n", encoding="utf-8")
            register = root / gate.REGISTER_REL
            register.write_text(json.dumps({"schema": gate.SCHEMA, "entries": [
                {"module": "engineering.tooling.demo.orphan", "reason": "",
                 "exercised_by": ["NONE"]},
            ]}), encoding="utf-8")
            with patch.object(gate, "TOOLS", {}):
                kinds = {finding["kind"] for finding in gate.build_findings(root, register)}
            self.assertIn("register-entry-unreasoned", kinds)

    def test_reports_a_tooling_module_nothing_registered_can_reach(self):
        # Issue M-10's completeness rule, and the one the shipped gate lacked: a module
        # added under src/engineering/tooling with no `__main__` guard is not a script
        # anyone can run, so the guard census cannot see it at all. It must still be
        # either a registered command or reachable from one. `plain.py` in the fixture
        # is exactly that case: unguarded, uncatalogued, imported by nobody.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            register = root / gate.REGISTER_REL
            register.write_text(json.dumps({"schema": gate.SCHEMA, "entries": []}),
                                encoding="utf-8")
            with patch.object(gate, "TOOLS", {}):
                kinds = {finding["kind"] for finding in gate.build_findings(root, register)}
            self.assertIn("unregistered-tooling-module", kinds)
            # A module directly under a domain stays a finding even when something
            # registered imports it: that is the boundary
            # tests/test_tooling_layout.py::test_inventory already holds, and the gate
            # must not be the looser of the two.
            command = root / "src" / "engineering" / "tooling" / "demo" / "command.py"
            command.write_text("from engineering.tooling.demo import plain\n", encoding="utf-8")
            tool = Tool("quality", "engineering.tooling.demo.command", False)
            with patch.object(gate, "TOOLS", {"command": tool}):
                gaps = {name for name, _ in gate.tooling_gaps(root, {"engineering.tooling.demo.command"})}
            self.assertIn("engineering.tooling.demo.plain", gaps,
                          "an imported domain-level module still needs its own entry")
            # One level deeper, reachability is enough: a helper inside a nested package
            # under a domain is implementation, not a command waiting to be registered.
            nested = root / "src" / "engineering" / "tooling" / "demo" / "sub"
            nested.mkdir()
            (nested / "helper.py").write_text("VALUE = 1\n", encoding="utf-8")
            command.write_text("from engineering.tooling.demo.sub import helper\n",
                               encoding="utf-8")
            with patch.object(gate, "TOOLS", {"command": tool}):
                gaps = {name for name, _ in gate.tooling_gaps(
                    root, {"engineering.tooling.demo.command"})}
            self.assertNotIn("engineering.tooling.demo.sub.helper", gaps)
            # Drop the import and the same nested module is an orphan again: the rule
            # follows reachability, not the presence of a file somewhere under the tree.
            command.write_text("VALUE = 0\n", encoding="utf-8")
            with patch.object(gate, "TOOLS", {"command": tool}):
                gaps = {name for name, _ in gate.tooling_gaps(
                    root, {"engineering.tooling.demo.command"})}
            self.assertIn("engineering.tooling.demo.sub.helper", gaps,
                          "a nested module nothing registered reaches must be reported")

    def test_tooling_surface_needs_no_exemption_at_this_revision(self):
        # The rule is not paid for with an allowlist: every module under
        # src/engineering/tooling is registered or reachable, and no exclusion entry
        # covers the tooling tree. If either stops being true, this fails.
        census = gate.summary(ROOT)
        self.assertEqual(census["tooling_modules_unregistered"], 0)
        self.assertGreater(census["tooling_modules"], 100)
        self.assertEqual([name for name in gate.load_register(REGISTER_PATH)
                          if name.startswith("engineering.tooling.")], [])

    def test_rejects_an_unknown_register_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            register = Path(tmp) / "uncatalogued-modules.json"
            register.write_text(json.dumps({"schema": "other/0", "entries": []}),
                                encoding="utf-8")
            with self.assertRaises(ValueError):
                gate.load_register(register)

    def test_gate_main_exits_nonzero_on_an_unregistered_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            (root / gate.REGISTER_REL).write_text(
                json.dumps({"schema": gate.SCHEMA, "entries": []}), encoding="utf-8")
            with patch.object(sys, "stdout", new_callable=io.StringIO):
                code = gate.main(["--root", str(root), "--register",
                                  str(root / gate.REGISTER_REL)])
            # With no catalog entries patched in, every fixture module is unregistered.
            self.assertEqual(code, 1, "an unguarded-by-catalog tree must not exit zero")


class DocumentationBoundaryTests(unittest.TestCase):
    """The boundary is only real if a reader can find it."""

    def test_required_sections_exist(self):
        text = DOC_PATH.read_text(encoding="utf-8")
        for heading in REQUIRED_DOC_HEADINGS:
            with self.subTest(heading=heading):
                self.assertIn(heading, text)

    def test_every_package_holding_excluded_scripts_is_named_in_the_guide(self):
        text = DOC_PATH.read_text(encoding="utf-8")
        packages = {".".join(name.split(".")[1:-1]) for name in
                    gate.load_register(REGISTER_PATH)}
        named = {package for package in packages if package and package != "engineering"}
        self.assertTrue(named)
        for package in sorted(named):
            with self.subTest(package=package):
                self.assertIn(f"src/engineering/{package.replace('.', '/')}/", text,
                              f"the guide never names src/engineering/{package}/ even though "
                              "it holds excluded scripts")

    def test_the_guide_names_the_gate_and_the_register(self):
        text = DOC_PATH.read_text(encoding="utf-8")
        self.assertIn("check_tooling_surface", text)
        self.assertIn("uncatalogued-modules.json", text)
        self.assertIn("measure_coverage", text)


if __name__ == "__main__":
    unittest.main()
