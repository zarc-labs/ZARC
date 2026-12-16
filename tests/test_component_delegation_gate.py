# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the component delegation gate, including its rejections.

A gate that only ever passes proves nothing, so every negative case below mutates one
record and asserts the specific failure it must produce.
"""
import csv
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from engineering.tooling.architecture.verify_component_delegation import (
    inspect, parse_qualifier)

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "src/engineering/tooling/architecture/verify_component_delegation.py"
# Fixtures live under the ignored build/ directory rather than the ambient temp
# location: a host whose TMP variable is not creatable makes the default location
# relative to the checkout, and a test must not scatter files through a tracked tree.
FIXTURES = ROOT / "build" / "component-delegation-fixtures"
COMPONENT_FIELDS = ("Component_ID", "Name", "Subsystem", "Type", "Responsibility",
                    "Capability_IDs", "Interface_IDs", "Applicable_Profiles", "Decision",
                    "Implementation_Status", "Delegation_Qualifier")
TRACE_FIELDS = ("Requirement_ID", "Component_ID", "Review_Note")
CLAUSE_FIELDS = ("Clause_ID", "Component_ID", "Review_Note")
HEADER_NOTE = "Scheduler contexts and budgets. DELEGATED TO ZEPHYR for run-time enforcement."
PROVIDES = ("src/runtime/core/include/zarc/scheduling.h#zarc_schedule_analyze "
            "src/runtime/core/include/zarc/scheduling.h#zarc_schedule_observe")


def qualifier(**overrides):
    fields = {
        "DELEGATED_TO": "Zephyr RTOS kernel scheduler and memory partition subsystem",
        "ALLOCATION_MARKER": "DELEGATED TO ZEPHYR",
        "ZARC_PROVIDES": PROVIDES,
        "ZARC_DOES_NOT_PROVIDE": "CPU time partitioning memory partitioning",
        "HARDWARE_DEMONSTRATION": "NOT RUN",
    }
    fields.update(overrides)
    return ";".join(key + ":" + fields[key] for key in fields)


def write_csv(path, fields, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def component(component_id, status, qualifier_value, type_name="Runtime library"):
    return {"Component_ID": component_id, "Name": component_id, "Subsystem": "SYS-RT",
            "Type": type_name, "Responsibility": "Does the declared thing.",
            "Capability_IDs": "CAP-06", "Interface_IDs": "INT-028",
            "Applicable_Profiles": "LAB;P", "Decision": "ADR-0002",
            "Implementation_Status": status, "Delegation_Qualifier": qualifier_value}


class ComponentDelegationGateTests(unittest.TestCase):
    def fixture(self, components, notes=None, clause_rows=()):
        """Build a checkout-shaped tree holding only what the gate reads."""
        root = self.root
        target = root / "src/engineering/tooling/architecture/verify_component_delegation.py"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TOOL, target)
        source = root / "src/runtime/core/include/zarc/scheduling.h"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(b"static inline int zarc_schedule_analyze(void);\n"
                           b"static inline int zarc_schedule_observe(void);\n")
        architecture = root / "docs/architecture/5.0.0"
        write_csv(architecture / "components.csv", COMPONENT_FIELDS, components)
        rows = [{"Requirement_ID": rid, "Component_ID": component_id, "Review_Note": note}
                for rid, component_id, note in (notes or [])]
        write_csv(architecture / "traceability/requirements-traceability.csv",
                  TRACE_FIELDS, rows)
        clauses = [dict(zip(CLAUSE_FIELDS, record)) for record in clause_rows]
        write_csv(architecture / "traceability/clause-traceability.csv", CLAUSE_FIELDS, clauses)
        return root

    def setUp(self):
        FIXTURES.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix=self.id().split(".")[-1] + "-",
                                         dir=str(FIXTURES)))
        self.addCleanup(shutil.rmtree, self.root, True)

    def delegated_set(self, value=None):
        return [
            component("CMP-004", "EXTERNAL_DELEGATED", value or qualifier(),
                      type_name="Zephyr subsystem"),
            component("CMP-003", "NOT_ASSESSED", "-"),
        ]

    def notes(self, count=2, note=HEADER_NOTE):
        return [(f"ZARC-RT-{index:03d}", "CMP-004", note) for index in range(1, count + 1)]

    def run_tool(self, root):
        return subprocess.run([sys.executable, str(root / "src/engineering/tooling/"
                                                   "architecture/verify_component_delegation.py")],
                              capture_output=True, text=True, timeout=60, check=False,
                              cwd=str(root))

    def test_clean_checkout_passes_and_reports_counts(self):
        result = subprocess.run([sys.executable, str(TOOL)], capture_output=True,
                                text=True, timeout=60, check=False, cwd=str(ROOT))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("EXTERNAL_DELEGATED=1", result.stdout)
        self.assertIn("20 requirement allocation(s) target CMP-004", result.stdout)
        self.assertIn("NOT_ASSESSED=29", result.stdout)

    def test_missing_status_columns_are_rejected(self):
        root = self.fixture([{"Component_ID": "CMP-004", "Type": "Zephyr subsystem"}])
        fields = tuple(field for field in COMPONENT_FIELDS if field not in
                       ("Implementation_Status", "Delegation_Qualifier"))
        write_csv(root / "docs/architecture/5.0.0/components.csv", fields,
                  [{"Component_ID": "CMP-004", "Type": "Zephyr subsystem"}])
        errors, stats = inspect(root)
        self.assertEqual(errors, ["components.csv: header is missing Implementation_Status, "
                                  "Delegation_Qualifier; the delegation record is mandatory"])
        self.assertEqual(stats, {})

    def test_allocation_without_marker_is_rejected_and_counted(self):
        root = self.fixture(self.delegated_set(), self.notes(3, "Scheduler budgets only."))
        errors, stats = inspect(root)
        self.assertEqual(stats["affected_allocations"], 3)
        self.assertEqual(stats["unqualified_allocations"], 3)
        self.assertEqual(len(errors), 3)
        for error, (rid, _, _) in zip(errors, self.notes(3)):
            self.assertIn(rid, error)
            self.assertIn("omits the required 'DELEGATED TO ZEPHYR' marker", error)
        self.assertEqual(self.run_tool(root).returncode, 1)

    def test_clause_allocation_requires_the_marker_too(self):
        root = self.fixture(self.delegated_set(), self.notes(1),
                               clause_rows=[("ZARC-RT-001.1", "CMP-004",
                                             "Inherits parent allocation R-092.")])
        errors, stats = inspect(root)
        self.assertEqual(stats["affected_allocations"], 2)
        self.assertEqual([error for error in errors if "ZARC-RT-001.1" in error],
                         ["ZARC-RT-001.1: allocated to CMP-004 whose status is "
                          "EXTERNAL_DELEGATED but the allocation omits the required "
                          "'DELEGATED TO ZEPHYR' marker in Review_Note"])

    def test_delegated_component_without_qualifier_is_rejected(self):
        root = self.fixture([component("CMP-004", "EXTERNAL_DELEGATED", "-",
                                         type_name="Zephyr subsystem")], [])
        errors, _ = inspect(root)
        self.assertEqual(len(errors), 1)
        self.assertIn("requires a Delegation_Qualifier of the form", errors[0])
        self.assertIn("DELEGATED_TO:<external subsystem>", errors[0])

    def test_unimplemented_component_also_needs_the_qualifier(self):
        rows = [component("CMP-004", "NOT_IMPLEMENTED", "-", type_name="Runtime service")]
        root = self.fixture(rows, [])
        errors, _ = inspect(root)
        self.assertIn("CMP-004: NOT_IMPLEMENTED requires a Delegation_Qualifier", errors[0])

    def test_incomplete_qualifier_field_set_is_rejected(self):
        broken = qualifier().replace("ZARC_DOES_NOT_PROVIDE:CPU time partitioning memory "
                                     "partitioning;", "")
        root = self.fixture(self.delegated_set(broken), self.notes(1))
        errors, stats = inspect(root)
        self.assertIn("CMP-004: EXTERNAL_DELEGATED requires a Delegation_Qualifier of the form",
                      "\n".join(errors))
        # The unparseable qualifier cannot supply a marker, so the count stays empty
        # instead of silently reporting the allocation as qualified.
        self.assertEqual(stats["affected_allocations"], 0)

    def test_hardware_demonstration_claim_is_rejected(self):
        root = self.fixture(self.delegated_set(
            qualifier(HARDWARE_DEMONSTRATION="PASSED ON NUCLEO-H7")), [])
        errors, _ = inspect(root)
        self.assertIn("HARDWARE_DEMONSTRATION must be 'NOT RUN'", "\n".join(errors))

    def test_unverifiable_zarc_provides_reference_is_rejected(self):
        for value, reason in ((qualifier(ZARC_PROVIDES="src/runtime/core/include/zarc/"
                                         "scheduling.h#zarc_schedule_missing"),
                               "referenced symbol is absent"),
                              (qualifier(ZARC_PROVIDES="src/runtime/does/not/exist.h#f"),
                               "referenced source file is absent"),
                              (qualifier(ZARC_PROVIDES="zarc_schedule_analyze"),
                               "not a path#symbol reference")):
            with self.subTest(value=value):
                root = self.fixture(self.delegated_set(value), self.notes(1))
                errors, _ = inspect(root)
                self.assertEqual(len(errors), 1)
                self.assertIn(reason, errors[0])

    def test_placeholder_and_unknown_status_are_rejected(self):
        rows = [component("CMP-004", "SORT_OF_DELEGATED", "-", type_name="Zephyr subsystem")]
        root = self.fixture(rows, [])
        errors, _ = inspect(root)
        self.assertEqual(errors, ["CMP-004: implementation status 'SORT_OF_DELEGATED' is "
                                  "outside NATIVE_PROVIDED/PARTIALLY_NATIVE/"
                                  "EXTERNAL_DELEGATED/NOT_IMPLEMENTED/NOT_ASSESSED"])

    def test_qualifier_on_non_delegated_status_is_rejected(self):
        rows = [component("CMP-003", "NATIVE_PROVIDED", qualifier())]
        root = self.fixture(rows, [])
        errors, _ = inspect(root)
        self.assertEqual(errors, ["CMP-003: NATIVE_PROVIDED must record "
                                  "'-' in Delegation_Qualifier"])

    def test_external_provider_type_conflicts_with_native_claim(self):
        rows = [component("CMP-004", "NATIVE_PROVIDED", "-", type_name="Zephyr subsystem")]
        root = self.fixture(rows, [])
        errors, _ = inspect(root)
        self.assertEqual(len(errors), 1)
        self.assertIn("names an external provider (matched subsystem)", errors[0])
        self.assertIn("claims ZARC-provided behaviour", errors[0])

    def test_empty_provides_field_is_rejected(self):
        rows = [component("CMP-004", "EXTERNAL_DELEGATED", qualifier(ZARC_PROVIDES=""),
                         type_name="Zephyr subsystem")]
        root = self.fixture(rows, [])
        errors, _ = inspect(root)
        self.assertEqual(errors, [
            "CMP-004: ZARC_PROVIDES is a placeholder",
            "CMP-004: ZARC_PROVIDES names no ZARC-implemented function"])

    def test_non_delegated_allocations_are_not_counted(self):
        root = self.fixture([component("CMP-003", "NOT_ASSESSED", "-")],
                               [("ZARC-SVC-001", "CMP-003", "Lifecycle.")])
        errors, stats = inspect(root)
        self.assertEqual(errors, [])
        self.assertEqual(stats["affected_allocations"], 0)
        self.assertEqual(stats["unassessed_components"], 1)

    def test_parse_qualifier_rejects_duplicate_and_unkeyed_fields(self):
        self.assertIsNone(parse_qualifier("DELEGATED_TO:Zephyr;DELEGATED_TO:other"))
        self.assertIsNone(parse_qualifier("DELEGATED_TO:Zephyr;unkeyed"))
        self.assertIsNotNone(parse_qualifier(qualifier()))


if __name__ == "__main__":
    unittest.main()
