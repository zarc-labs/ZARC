# SPDX-License-Identifier: Apache-2.0
"""The B03 generated-composition Robot suite is gated by a caller that really emits its variables.

Residue item 3 asked for `distributed-composition.robot` to move from DEFERRED to GATED via a caller
emitting the B03 `BOARD` / `ELF` / `EXPECTED` preconditions. Measured at this revision the caller and
the hosted invocation already exist, so what this suite defends is the *declaration*: the gate entry
must keep naming a workflow that reaches a caller that keeps emitting exactly the variables the suite
consumes. If any leg is edited away, the record becomes a false claim and one of these tests fails.

Expectations are read from independent artefacts: the .robot file declares which variables it needs,
the pinned governance record declares which suites are gated, and the workflow declares what it runs.
Nothing here runs Renode, a compiler or an emulator.
"""
from pathlib import Path
import ast
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
ROBOT = ROOT / "simulation" / "renode" / "distributed-composition.robot"
CALLER = ROOT / "src" / "engineering" / "simulation" / "distributed_topology_build.py"
GATE = ROOT / ".github" / "workflows" / "verify-native-core.yml"
CONSOLIDATED = ROOT / ".github" / "workflows" / "main-verification.yml"
RECORD = ROOT / "simulation" / "lab-suite-gating.json"


def robot_contract():
    """The variables and case name the suite itself demands."""
    text = ROBOT.read_text(encoding="utf-8")
    return sorted(set(re.findall(r"\$\{([A-Z_][A-Z0-9_]*)\}", text))), text


def caller_ast():
    return ast.parse(CALLER.read_text(encoding="utf-8"))


def module_constant(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == name for target in node.targets):
            return node.value.value if isinstance(node.value, ast.Constant) else None
    raise AssertionError("constant not declared: " + name)


def emitted_variables(tree):
    """Every `--variable KEY:VALUE` the caller passes, from the argument lists in its source."""
    found = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.List):
            continue
        for index, element in enumerate(node.elts[:-1]):
            if isinstance(element, ast.Constant) and element.value == "--variable":
                following = node.elts[index + 1]
                if isinstance(following, ast.BinOp) and isinstance(following.left, ast.Constant):
                    match = re.match(r"^([A-Z_]+):", str(following.left.value))
                    if match:
                        found.add(match.group(1))
    return found


class RobotSuiteContractTests(unittest.TestCase):
    def test_the_suite_declares_exactly_the_b03_preconditions(self):
        variables, _ = robot_contract()
        self.assertEqual(variables, ["BOARD", "ELF", "EXPECTED"])
        self.assertEqual(module_constant(caller_ast(), "ROBOT"),
                         "simulation/renode/distributed-composition.robot")

    def test_the_suite_has_one_case_and_the_caller_names_it(self):
        _, text = robot_contract()
        section = text.split("*** Test Cases ***", 1)
        self.assertEqual(len(section), 2, "the suite lost its Test Cases section")
        cases = [line.strip() for line in section[1].splitlines()
                 if line.strip() and not line.startswith(" ")]
        self.assertEqual(cases, ["Generated ECU composition matches local expected result"])
        self.assertEqual(module_constant(caller_ast(), "CASE"), cases[0])


class CallerEmissionTests(unittest.TestCase):
    def test_the_caller_emits_every_variable_the_suite_consumes(self):
        variables, _ = robot_contract()
        emitted = emitted_variables(caller_ast())
        self.assertEqual(emitted, set(variables))
        # Positive control on the probe itself: an unanchored scan would also find the unrelated
        # --variable uses in other modules, so scope is proven by the exact set, not by emptiness.
        self.assertEqual(len(re.findall(r'"--variable"', CALLER.read_text(encoding="utf-8"))), 3)

    def test_the_board_and_platform_description_the_caller_pins_exist(self):
        tree = caller_ast()
        board = module_constant(tree, "BOARD")
        model = module_constant(tree, "MODEL")
        self.assertEqual(board, "nucleo_h743zi")
        self.assertEqual(model, "simulation/renode/nucleo_h743zi.repl")
        self.assertTrue((ROOT / model).is_file(), "the mapped platform description is absent")
        self.assertIn(board, GATE.read_text(encoding="utf-8"),
                      "the gate builds a different board than the caller claims")

    def test_expected_is_plan_derived_before_the_emulator_is_asked_for_it(self):
        # WP13: the emulator must not be the source of its own expectation. The caller compares the
        # host composition against the plan first, and only then hands a plan-derived line to Renode.
        tree = caller_ast()
        execute = next(node for node in tree.body
                       if isinstance(node, ast.FunctionDef) and node.name == "execute")
        order = []
        for node in ast.walk(execute):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in (
                    "validate_observation", "execute_renode"):
                order.append((node.lineno, node.func.id))
        self.assertIn("validate_observation", [name for _, name in order])
        self.assertIn("execute_renode", [name for _, name in order])
        self.assertLess(min(line for line, name in order if name == "validate_observation"),
                        min(line for line, name in order if name == "execute_renode"))
        plan = next(node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "plan")
        self.assertIn("expected_start", ast.dump(plan),
                      "the plan no longer derives the expected start state")

    def test_the_emulator_leg_still_declares_itself_scoped(self):
        text = CALLER.read_text(encoding="utf-8")
        for token in ("NOT RUN", "PER_ECU_CANDIDATE_COMPOSITION_WITHOUT_REMOTE_SERVICE_TRANSPORT"):
            self.assertIn(token, text)
        self.assertIn('"deployment": "NOT RUN"', text)
        self.assertIn('"physical_hardware": "NOT RUN"', text)


class GatingRecordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(RECORD.read_text(encoding="utf-8"))
        cls.entries = {entry["path"]: entry for entry in cls.record["suites"]}

    def test_the_suite_is_gated_on_a_workflow_that_exists(self):
        entry = self.entries["simulation/renode/distributed-composition.robot"]
        self.assertEqual(entry["status"], "GATED")
        self.assertEqual(entry["gate"], ".github/workflows/verify-native-core.yml")
        self.assertTrue((ROOT / entry["gate"]).is_file())
        self.assertTrue(entry["executor"].strip())
        self.assertIn("distributed_topology_build", entry["executor"])

    def test_the_gate_is_reachable_from_the_consolidated_verdict(self):
        # "GATED" is defined by the record's own scope string as an invoked executor in a workflow
        # reachable from main-verification.yml, so the reachability claim is checkable, not decorative.
        text = CONSOLIDATED.read_text(encoding="utf-8")
        self.assertIn("uses: ./.github/workflows/verify-native-core.yml", text)

    def test_the_gate_actually_invokes_the_caller_with_the_emulator_leg_enabled(self):
        text = GATE.read_text(encoding="utf-8")
        self.assertIn("from engineering.simulation.distributed_topology_build import execute", text)
        self.assertIn("renode=True", text)
        self.assertIn("zephyr_workspace=out", text)
        self.assertIn("renode-test", text)

    def test_the_deferred_reason_was_replaced_rather_than_deleted(self):
        entry = self.entries["simulation/renode/distributed-composition.robot"]
        self.assertNotIn("M-01", entry["admission"])
        self.assertIn("basis", entry)
        self.assertGreater(len(entry["basis"]), 200)
        self.assertIn("distributed_topology_build.py", entry["basis"])

    def test_deferral_is_still_used_where_it_is_true(self):
        # Positive control: the flip above is one entry, not a global change of posture.
        deferred = [path for path, entry in self.entries.items() if entry["status"] == "DEFERRED"]
        self.assertEqual(len(deferred), 3)
        for path in deferred:
            self.assertGreater(len(self.entries[path].get("reason", "").strip()), 40)
        gated = [entry for entry in self.record["suites"]
                 if entry["status"] == "GATED" and "M-01" in entry.get("admission", "")]
        self.assertEqual(len(gated), 11, "the 2026-12-18 admitted count moved; see "
                                        "tests/simulation/test_lab_suite_gating.py")

    def test_every_robot_suite_on_disk_is_still_listed(self):
        # The completeness rule the gating suite enforces, restated here so this lane cannot leave a
        # suite unlisted while editing the record.
        on_disk = sorted(str(path.relative_to(ROOT)).replace("\\", "/")
                         for base in (ROOT / "simulation", ROOT / "src" / "runtime")
                         if base.is_dir() for path in base.rglob("*.robot"))
        self.assertEqual(sorted(self.entries), on_disk)


if __name__ == "__main__":
    unittest.main()
