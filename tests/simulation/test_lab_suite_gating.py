# SPDX-License-Identifier: Apache-2.0
"""Lab suite gating completeness (M-01 defect class).

Every Robot suite tracked under simulation/ or src/runtime/ must appear in
simulation/lab-suite-gating.json as GATED (with an existing gate workflow) or
DEFERRED (with a non-empty reason). Discovery that yields zero suites, an empty
inventory, or drift between disk and inventory fails the test, so a suite can
never be silently unlisted or silently ungated.
"""
from pathlib import Path
import json
import unittest

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "simulation" / "lab-suite-gating.json"


def disk_suites():
    found = []
    for base in (ROOT / "simulation", ROOT / "src" / "runtime"):
        if base.is_dir():
            found.extend(str(path.relative_to(ROOT)).replace("\\", "/")
                         for path in base.rglob("*.robot"))
    return sorted(found)


def inventory():
    return json.loads(INVENTORY.read_text(encoding="utf-8"))


class LabSuiteGating(unittest.TestCase):
    def test_discovery_is_non_empty(self):
        suites = disk_suites()
        # A gate whose selection can be empty is the known defect class;
        # zero discovery here must fail, not pass vacuously.
        self.assertGreater(len(suites), 0, "Robot suite discovery yielded zero suites")
        self.assertEqual(len(suites), len(set(suites)), "duplicate discovered suite paths")

    def test_inventory_covers_disk_exactly(self):
        suites = disk_suites()
        data = inventory()
        declared = [entry["path"] for entry in data["suites"]]
        self.assertGreater(len(declared), 0, "lab suite inventory is empty")
        self.assertEqual(len(declared), len(set(declared)), "duplicate inventory paths")
        self.assertEqual(sorted(declared), suites,
                         "inventory drifted from Robot suites present on disk")

    def test_every_entry_is_actionable(self):
        data = inventory()
        for entry in data["suites"]:
            with self.subTest(suite=entry["path"]):
                self.assertIn(entry["status"], ("GATED", "DEFERRED"))
                self.assertTrue((ROOT / entry["path"]).is_file(),
                                "inventory references a missing suite")
                if entry["status"] == "GATED":
                    gate = entry.get("gate")
                    self.assertIsInstance(gate, str) and self.assertTrue(gate)
                    self.assertTrue((ROOT / gate).is_file(),
                                    "GATED entry names a gate workflow that does not exist")
                    self.assertTrue(entry.get("executor", "").strip(),
                                    "GATED entry without an executor description")
                else:
                    self.assertIsNone(entry.get("gate"))
                    self.assertGreater(len(entry.get("reason", "").strip()), 40,
                                       "DEFERRED entry needs a substantive reason")

    def test_admitted_lab_cases_stay_supported_by_lab_py(self):
        data = inventory()
        cases = set()
        for line in self.subprocess_text("simulation/renode/lab.py").splitlines():
            cases.add(line.strip())
        admitted = [entry for entry in data["suites"]
                    if entry["status"] == "GATED"
                    and "M-01" in entry.get("admission", "")]
        self.assertEqual(len(admitted), 11, "M-01 admitted case count drifted")
        for entry in admitted:
            case = Path(entry["path"]).stem
            self.assertIn(case, cases,
                          f"gate selection references unsupported lab case: {case}")

    @staticmethod
    def subprocess_text(file):
        import ast
        source = (ROOT / file).read_text(encoding="utf-8")
        tree = ast.parse(source)
        tuples = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Tuple):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        tuples[target.id] = tuple(
                            element.value for element in node.value.elts
                            if isinstance(element, ast.Constant))
        peripherals = tuples["PERIPHERALS"]
        return "\n".join(peripherals)


if __name__ == "__main__":
    unittest.main()
