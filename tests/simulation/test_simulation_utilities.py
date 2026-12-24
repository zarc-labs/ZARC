# SPDX-License-Identifier: Apache-2.0
"""The shared simulation bounded-integer rule and the sites that must use it."""
import ast
from pathlib import Path
import unittest

from engineering.simulation._utilities import require_bounded_integer
from engineering.simulation.can_linux import integer as can_integer
from engineering.simulation.commonapi_contract import integer as commonapi_integer
from engineering.simulation.communication_canopen import integer as canopen_integer
from engineering.simulation.communication_flexray import integer as flexray_integer
from engineering.simulation.gptp_quality import integer as gptp_integer
from engineering.simulation.isobus_gateway import integer as gateway_integer
from engineering.simulation.service_ipc import integer as ipc_integer
from engineering.simulation.transport_freshness import integer as clock_integer
from engineering.simulation.tsn_gate import integer as gate_integer

SIMULATION = Path(__file__).resolve().parents[2] / "src/engineering/simulation"
SITES = (can_integer, commonapi_integer, canopen_integer, flexray_integer, gptp_integer,
         gateway_integer, ipc_integer, clock_integer, gate_integer)


class SharedBoundedIntegerTests(unittest.TestCase):
    def test_boundaries_are_inclusive_and_the_value_is_returned(self):
        self.assertEqual(require_bounded_integer(5, 0, 10), 5)
        self.assertEqual(require_bounded_integer(0, 0, 10), 0)
        self.assertEqual(require_bounded_integer(10, 0, 10), 10)
        self.assertEqual(require_bounded_integer(-3, -3, 3), -3)

    def test_message_names_field_range_and_refused_value(self):
        with self.assertRaises(ValueError) as caught:
            require_bounded_integer(11, 0, 10, "gate field")
        message = str(caught.exception)
        self.assertIn("gate field", message)
        self.assertIn("0..10", message)
        self.assertIn("11", message)

    def test_only_exact_int_passes_the_type_rule(self):
        for value in (True, False, 5.0, "5", None, [5]):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    require_bounded_integer(value, 0, 10, "field")

    def test_refused_value_repr_is_bounded(self):
        with self.assertRaises(ValueError) as caught:
            require_bounded_integer("x" * 500, 0, 10, "field")
        self.assertLessEqual(len(str(caught.exception)), 140)

    def test_every_merged_site_keeps_its_own_field_label(self):
        for site in SITES:
            with self.subTest(site=site.__module__):
                self.assertEqual(site(1, 0, 4), 1)
                with self.assertRaises(ValueError) as caught:
                    site(9, 0, 4)
                message = str(caught.exception)
                self.assertIn("0..4", message)
                self.assertNotIn("got 1", message)

    def test_simulation_no_longer_copies_the_validator_body(self):
        """Census guard: no simulation module re-implements the shared rule locally.

        The measured shape is a pure validator: one test of exactly
        ``type(v) is not int or not low <= v <= high``, a ValueError, then ``return v``.
        Three sites keep a local copy deliberately and are not that shape:
        observation_receiver._uint raises the module's ReceiverError wire vocabulary,
        diagnostic_uds.dtc_mapping returns a mapping lookup rather than the value, and
        communication_coap._header / native_models._stimulus validate several fields in
        one compound condition.
        """
        copies = []
        for path in sorted(SIMULATION.glob("*.py")):
            if path.name == "_utilities.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for function in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
                body = [s for s in function.body if not isinstance(s, ast.Expr)]
                if len(body) != 2 or not isinstance(body[0], ast.If) or len(body[0].body) != 1:
                    continue
                statement = body[0].body[0]
                if not isinstance(statement, ast.Raise) or not isinstance(body[1], ast.Return):
                    continue
                if not (isinstance(statement.exc, ast.Call)
                        and getattr(statement.exc.func, "id", None) == "ValueError"):
                    continue
                test = body[0].test
                if not (isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or)
                        and len(test.values) == 2):
                    continue
                guarded, bound = test.values
                if not (isinstance(guarded, ast.Compare)
                        and ast.unparse(guarded).startswith("type(")):
                    continue
                value = ast.unparse(guarded).split("(")[1].rstrip(")")
                if ast.unparse(body[1].value) != value:
                    continue
                if not (isinstance(bound, ast.UnaryOp) and isinstance(bound.op, ast.Not)
                        and isinstance(bound.operand, ast.Compare)
                        and len(bound.operand.comparators) == 2):
                    continue
                copies.append(f"{path.name}:{function.lineno} {function.name}")
        self.assertEqual(copies, [], f"copied bounded-integer validators remain: {copies}")


if __name__ == "__main__":
    unittest.main()
