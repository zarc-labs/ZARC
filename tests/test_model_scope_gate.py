"""Model scope gate regression: the record must match what the repository imports.

Every negative case below mutates one fact in an otherwise consistent fixture and
asserts the specific finding that appears, so the gate is shown to fail on drift
rather than merely passing on the current tree. The last case runs the gate against
this repository's real ``simulation/virtual-lab/models/model-scope.json``.
"""
# SPDX-License-Identifier: MIT
import copy
import json
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.catalog import TOOLS
from engineering.tooling.simulation.verify_model_scope import (
    SCHEMA, SCOPE_MARKER, check, is_residue)

ROOT = Path(__file__).resolve().parents[1]

CAN_SOURCE = """\"\"\"Behavioural CAN stand-in.

MODEL_SCOPE: behavioural-approximation, not protocol-conformant.
\"\"\"
# SPDX-License-Identifier: MIT
MODEL_ERROR_PASSIVE_ABOVE = 10
MODEL_BUS_OFF_ABOVE = 20
STANDARD_ERROR_PASSIVE_ABOVE = 128
STANDARD_BUS_OFF_ABOVE = 256


class CANController:
    def inject_error(self):
        self.error_count += 1
        if self.error_count > MODEL_ERROR_PASSIVE_ABOVE:
            self.bus_state = "PASSIVE"
        if self.error_count > MODEL_BUS_OFF_ABOVE:
            self.bus_state = "BUS_OFF"
"""

MANIFEST = {
    "schema": SCHEMA,
    "model_scope": SCOPE_MARKER,
    "protocol_conformant": False,
    "scope_marker_files": ["simulation/virtual-lab/models/peripherals/can.py"],
    "entries": [
        {"path": "vehicle-plant", "integration": "integrated",
         "production_importers": ["src/engineering/simulation/p01_demo.py"],
         "test_importers": [], "workflow_references": [],
         "documentation_references": [], "in_tree_dependents": []},
        {"path": "peripherals", "integration": "unintegrated", "candidate_only": True,
         "production_importers": [], "test_importers": [], "workflow_references": [],
         "documentation_references": [], "in_tree_dependents": []},
        {"path": "processors", "integration": "documentation-only", "candidate_only": True,
         "readme": True, "limitation_text": "planning entries, not admitted models",
         "production_importers": [], "test_importers": [], "workflow_references": [],
         "documentation_references": [], "in_tree_dependents": []},
    ],
    "can_model": {"source": "simulation/virtual-lab/models/peripherals/can.py",
                  "model_error_passive_above": 10, "model_bus_off_above": 20,
                  "standard_error_passive_above": 128, "standard_bus_off_above": 256},
    "ecu_inventory": {"path": "simulation/virtual-lab/inventory/ecu-instances.json",
                      "instances": 2, "top_level_keys": 4},
    "disambiguation": {"model_tree": "simulation/virtual-lab/models",
                       "consumed_module": "src/engineering/simulation/virtual_lab.py",
                       "integration": "integrated",
                       "consumers": ["src/engineering/simulation/native_ecu.py"],
                       "documented_in": ["simulation/virtual-lab/README.md"]},
}

README = """# Model tree scope record

MODEL_SCOPE: behavioural-approximation, not protocol-conformant.

| Path | Status |
| --- | --- |
| `vehicle-plant/` | integrated |
| `peripherals/` | unintegrated (candidate only) |
| `processors/` | documentation-only |
"""

ECU_INVENTORY = {"schema": "zarc.vhl-ecu-instances/1", "status": "PROPOSED",
                 "instances": [{"id": "ECU-A"}, {"id": "ECU-B"}],
                 "counts": {"total": 2, "firmware_built": 0}}


def write(root, relative, text):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def build(root, manifest=None):
    """A repository whose declared scope record is true, before any mutation."""
    manifest = copy.deepcopy(MANIFEST if manifest is None else manifest)
    write(root, "simulation/virtual-lab/models/README.md", README)
    write(root, "simulation/virtual-lab/models/peripherals/can.py", CAN_SOURCE)
    write(root, "simulation/virtual-lab/models/peripherals/__init__.py",
          "from .can import CANController\n")
    write(root, "simulation/virtual-lab/models/processors/README.md",
          "These are planning entries, not admitted hardware models.\n")
    write(root, "simulation/virtual-lab/models/vehicle-plant/p01_thermal.py", "STEP_MS = 100\n")
    write(root, "simulation/virtual-lab/inventory/ecu-instances.json",
          json.dumps(ECU_INVENTORY, indent=2) + "\n")
    write(root, "simulation/virtual-lab/README.md",
          "See models/model-scope.json and src/engineering/simulation/virtual_lab.py.\n")
    write(root, "src/engineering/simulation/virtual_lab.py", "class FunctionalVehicleLab: pass\n")
    write(root, "src/engineering/simulation/native_ecu.py",
          "from .virtual_lab import FunctionalVehicleLab\n")
    write(root, "src/engineering/simulation/p01_demo.py",
          "import runpy\n"
          "runpy.run_path('simulation/virtual-lab/models/vehicle-plant/p01_thermal.py')\n")
    write(root, "simulation/virtual-lab/models/model-scope.json",
          json.dumps(manifest, indent=2) + "\n")
    return manifest


class ModelScopeGateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve()
        self.addCleanup(self.temporary.cleanup)

    def mutated(self, change):
        """Build a consistent fixture, apply one mutation, and return the verdict."""
        build(self.root)
        change(self.root)
        return check(self.root)

    def result_with(self, manifest):
        build(self.root, manifest)
        return check(self.root)

    def findings_containing(self, result, fragment):
        return [finding for finding in result["findings"] if fragment in finding]

    def test_consistent_record_completes_without_acceptance_claim(self):
        result = self.result_with(MANIFEST)
        self.assertEqual(result["verdict"], "RECORDS_COMPLETE")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["approval_authenticity"], "NOT VERIFIED")
        self.assertEqual(result["subtrees"]["processors"], "documentation-only")

    def test_new_production_importer_against_unintegrated_declaration(self):
        def change(root):  # a production file starts importing the candidate subtree
            write(root, "src/engineering/uses_peripherals.py",
                  "from simulation import unused  # models/peripherals is used below\n")
        result = self.mutated(change)
        self.assertEqual(result["verdict"], "HOLD")
        self.assertTrue(self.findings_containing(
            result, "peripherals: declared unintegrated while production importers exist"))
        self.assertTrue(self.findings_containing(
            result, "peripherals: declared production_importers []"))

    def test_declared_integrated_subtree_losing_every_importer(self):
        def change(root):
            (root / "src/engineering/simulation/p01_demo.py").unlink()
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "vehicle-plant: declared integrated but no production importer exists"))

    def test_moved_importer_is_reported_as_drift(self):
        def change(root):
            path = root / "src/engineering/simulation/p01_demo.py"
            write(root, "src/engineering/other_runner.py", path.read_text(encoding="utf-8"))
            path.unlink()
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "vehicle-plant: declared production_importers "
                    "['src/engineering/simulation/p01_demo.py'] != observed "
                    "['src/engineering/other_runner.py']"))

    def test_documentation_only_processors_gaining_source_fails(self):
        def change(root):
            write(root, "simulation/virtual-lab/models/processors/cortex_m7.py", "class M7: pass\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "processors: declared documentation-only but carries"))

    def test_documentation_only_processors_losing_readme_fails(self):
        def change(root):
            (root / "simulation/virtual-lab/models/processors/README.md").unlink()
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "processors: documentation-only entry has no README.md"))

    def test_undeclared_subtree_fails_the_set_check(self):
        def change(root):
            write(root, "simulation/virtual-lab/models/wiring/harness.py", "VALUE = 1\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(result, "declared subtree set"))
        self.assertTrue(self.findings_containing(result, "wiring"))

    def test_ecu_instance_added_without_updating_the_record(self):
        def change(root):
            inventory = copy.deepcopy(ECU_INVENTORY)
            inventory["instances"].append({"id": "ECU-C"})
            inventory["counts"]["total"] = 3
            write(root, "simulation/virtual-lab/inventory/ecu-instances.json",
                  json.dumps(inventory, indent=2) + "\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "ecu_inventory: 2 declared, 3 present"))

    def test_ecu_counts_total_internal_inconsistency(self):
        def change(root):
            inventory = copy.deepcopy(ECU_INVENTORY)
            inventory["counts"]["total"] = 9
            write(root, "simulation/virtual-lab/inventory/ecu-instances.json",
                  json.dumps(inventory, indent=2) + "\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(result, "counts.total 9 != 2 instances"))

    def test_key_count_conflated_with_instance_count(self):
        manifest = copy.deepcopy(MANIFEST)
        manifest["ecu_inventory"]["instances"] = 4  # the top-level key count, not instances
        result = self.result_with(manifest)
        self.assertTrue(self.findings_containing(
            result, "key count and instance count must not be conflated"))

    def test_can_threshold_aligned_to_the_standard_without_declaration(self):
        def change(root):
            path = root / "simulation/virtual-lab/models/peripherals/can.py"
            path.write_text(path.read_text(encoding="utf-8")
                            .replace("MODEL_BUS_OFF_ABOVE = 20", "MODEL_BUS_OFF_ABOVE = 256"),
                            encoding="utf-8", newline="\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "can_model: MODEL_BUS_OFF_ABOVE declared 20, source 256"))

    def test_threshold_hardcoded_against_the_declared_constants(self):
        def change(root):
            path = root / "simulation/virtual-lab/models/peripherals/can.py"
            path.write_text(path.read_text(encoding="utf-8").replace(
                "self.error_count > MODEL_BUS_OFF_ABOVE", "self.error_count > 20"),
                encoding="utf-8", newline="\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "can_model: inject_error no longer evaluates MODEL_BUS_OFF_ABOVE"))

    def test_can_declaration_aligned_but_divergence_no_longer_recorded(self):
        manifest = copy.deepcopy(MANIFEST)
        manifest["can_model"]["model_bus_off_above"] = 256
        result = self.result_with(manifest)
        self.assertTrue(self.findings_containing(
            result, "can_model: no divergence from the standard thresholds is recorded"))

    def test_scope_marker_removed_from_the_model_source(self):
        def change(root):
            path = root / "simulation/virtual-lab/models/peripherals/can.py"
            path.write_text(path.read_text(encoding="utf-8")
                            .replace(SCOPE_MARKER, "CAN peripheral model"), encoding="utf-8",
                            newline="\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "can_model: simulation/virtual-lab/models/peripherals/can.py "
                    "lost the MODEL_SCOPE designation"))
        self.assertTrue(self.findings_containing(
            result, "scope marker text lost from simulation/virtual-lab/models/peripherals/can.py"))

    def test_readme_row_contradicts_the_manifest(self):
        def change(root):
            path = root / "simulation/virtual-lab/models/README.md"
            path.write_text(path.read_text(encoding="utf-8")
                            .replace("| `peripherals/` | unintegrated (candidate only) |",
                                     "| `peripherals/` | integrated |"),
                            encoding="utf-8", newline="\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "README.md row for peripherals does not state 'unintegrated'"))

    def test_disambiguation_consumer_added_without_declaration(self):
        def change(root):
            write(root, "src/engineering/simulation/new_consumer.py",
                  "from .virtual_lab import FunctionalVehicleLab\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(result, "disambiguation: declared consumers"))

    def test_disambiguation_document_stops_naming_both_concepts(self):
        def change(root):
            write(root, "simulation/virtual-lab/README.md", "The lab has one component.\n")
        result = self.mutated(change)
        self.assertTrue(self.findings_containing(
            result, "no longer names both concepts"))

    def test_entry_missing_reference_keys_is_reported_not_crashing(self):
        manifest = copy.deepcopy(MANIFEST)
        del manifest["entries"][1]["in_tree_dependents"]
        result = self.result_with(manifest)
        self.assertEqual(result["verdict"], "HOLD")
        self.assertEqual(len(result["findings"]), 1)
        self.assertIn("declaration missing keys ['in_tree_dependents']", result["findings"][0])

    def test_unintegrated_entry_must_be_marked_candidate_only(self):
        manifest = copy.deepcopy(MANIFEST)
        del manifest["entries"][1]["candidate_only"]
        result = self.result_with(manifest)
        self.assertTrue(self.findings_containing(
            result, "peripherals: unintegrated entry must declare candidate_only true"))

    def test_manifest_identity_fields_are_refused(self):
        for field, value in (("schema", "zarc.other/1"), ("model_scope", "production-grade")):
            with self.subTest(field=field):
                manifest = copy.deepcopy(MANIFEST)
                manifest[field] = value
                build(self.root, manifest)
                with self.assertRaises(ValueError):
                    check(self.root)

    def test_absent_manifest_is_refused(self):
        build(self.root)
        (self.root / "simulation/virtual-lab/models/model-scope.json").unlink()
        with self.assertRaises(ValueError):
            check(self.root)

    RESIDUE_TEXT = "src/engineering/simulation/virtual_lab.py\n" \
                   "simulation/virtual-lab/models/peripherals/can.py\n"
    RESIDUE_PATHS = ("src/zarc_engineering.egg-info/SOURCES.txt",
                     "src/build/lib/src/engineering/simulation/virtual_lab.py",
                     "src/engineering/simulation/__pycache__/virtual_lab.cpython-314.txt",
                     "src/.venv/lib/src/engineering/simulation/virtual_lab.py")

    def test_packaging_residue_naming_the_module_is_not_an_importer(self):
        """A build performed in the tree must not decide the verdict.

        ``SOURCES.txt`` enumerates authored paths as plain text, so an in-place
        install previously made the gate report a generated file as a consumer of
        the consumed lab module and an importer of the candidate subtree, failing an
        accurate record for reasons that had nothing to do with the repository.
        """
        def change(root):
            for rel in self.RESIDUE_PATHS:
                write(root, rel, self.RESIDUE_TEXT)
        result = self.mutated(change)
        self.assertEqual(result["verdict"], "RECORDS_COMPLETE", result["findings"])

    def test_the_same_text_outside_residue_still_counts(self):
        """The exclusion is scoped to generated paths, not to the content pattern."""
        def change(root):
            write(root, "src/engineering/simulation/residue_probe.py", self.RESIDUE_TEXT)
        result = self.mutated(change)
        self.assertEqual(result["verdict"], "HOLD")
        self.assertTrue(self.findings_containing(result, "disambiguation: declared consumers"))
        self.assertTrue(self.findings_containing(
            result, "peripherals: declared unintegrated while production importers exist"))

    def test_a_record_that_cites_residue_is_refused_by_name(self):
        """A dirty tree cannot be laundered into evidence by declaring its output."""
        for key, mutate in (
            ("disambiguation", lambda m: m["disambiguation"]["consumers"].append(
                "src/zarc_engineering.egg-info/SOURCES.txt")),
            ("entry", lambda m: m["entries"][1]["production_importers"].append(
                "src/build/lib/src/engineering/simulation/virtual_lab.py")),
        ):
            with self.subTest(record=key):
                manifest = copy.deepcopy(MANIFEST)
                mutate(manifest)
                result = self.result_with(manifest)
                self.assertEqual(result["verdict"], "HOLD")
                self.assertTrue(
                    self.findings_containing(result, "cites generated packaging output"))

    def test_the_residue_rule_names_generated_paths_only(self):
        """Authored source shapes must never match, or the gate gains a blind spot."""
        for rel in self.RESIDUE_PATHS:
            with self.subTest(residue=rel):
                self.assertTrue(is_residue(rel))
        for rel in ("src/engineering/simulation/build_notes.py",
                    "src/engineering/pipeline/dist_report.py",
                    "docs/simulation/venv-limits.md",
                    "src/engineering/simulation/virtual_lab.py"):
            with self.subTest(authored=rel):
                self.assertFalse(is_residue(rel))

    def test_registered_as_a_catalogued_tool(self):
        self.assertEqual(TOOLS["verify_model_scope"].module,
                         "engineering.tooling.simulation.verify_model_scope")
        self.assertTrue(TOOLS["verify_model_scope"].executable)

    def test_real_repository_record_matches_the_real_repository(self):
        result = check(ROOT)  # the shipped model-scope.json must describe the shipped tree
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["verdict"], "RECORDS_COMPLETE")
        self.assertEqual(result["declared_ecu_instances"], 6)
        self.assertEqual(result["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
