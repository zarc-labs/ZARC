# SPDX-License-Identifier: Apache-2.0
"""Drive the converted Genesis guards with bad input and read back what they say [GEN-REFUSE].

`tests/test_actionable_refusal_pattern.py` counts, tree-wide, how many refusal texts are still short
noun phrases routed through a guard helper. That count can only shrink, but a count is not a proof:
a text could be made long without telling the engineer anything. This module is the behavioural half
for the twelve Genesis modules and the two simulation modules converted alongside them -- each test
feeds one guard genuinely bad input and asserts the raised text names the field path that was refused
AND the condition that would have been accepted.

Nothing here runs a bench, a guest, a socket or a network. Every input is a synthetic byte string or
a temp file built in-test, so a refusal is reached by the normal argument-validation path only.
"""
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engineering.integration.oaif.edition6_candidate import CandidateRefusal, _read_json  # noqa: E402
from engineering.integration.oaif.edition6_data_projection import compare_peer  # noqa: E402
from engineering.integration.oaif.edition6_peer_session import MAX_BYTES, finite_tree  # noqa: E402
from engineering.simulation.genesis_capture import MAX_CAPTURE, inspect as inspect_capture  # noqa: E402
from engineering.simulation.genesis_diagnostics import DiagnosticRefusal, decode  # noqa: E402
from engineering.simulation.genesis_scenario import load as load_scenario  # noqa: E402
from engineering.simulation.p01_interactive import validate_operation  # noqa: E402
from engineering.simulation.p01_interactive_cli import decode as decode_request  # noqa: E402
from engineering.simulation.oaif6_can_binding import parse_selector  # noqa: E402
from engineering.simulation.oaif6_someip_diagnostics import response_packet  # noqa: E402
from engineering.simulation.reference_topology import indexed  # noqa: E402


class RefusalTextTests(unittest.TestCase):
    """Each refusal must name its field path and its expectation, not just a noun phrase."""

    def assert_actionable(self, error, field, expectation):
        text = str(error)
        self.assertIn(":", text, msg="no field path separator in " + text)
        self.assertIn(field, text, msg="refusal does not name " + field + ": " + text)
        self.assertIn(expectation, text, msg="refusal does not state the expectation: " + text)
        return text

    def test_candidate_duplicate_member_keeps_its_code_and_names_the_rule(self):
        with self.assertRaises(CandidateRefusal) as ctx:
            _read_json(b'{"a": 1, "a": 2}')
        self.assertEqual(ctx.exception.code, "DUPLICATE_KEY")
        text = self.assert_actionable(ctx.exception, "member names", "unique")
        self.assertTrue(text.startswith("DUPLICATE_KEY: "), text)

    def test_peer_session_string_bound_names_the_observed_length(self):
        oversized = "x" * (MAX_BYTES + 5)
        with self.assertRaises(ValueError) as ctx:
            finite_tree(oversized)
        self.assert_actionable(ctx.exception, "JSON string length " + str(len(oversized)),
                               "expected at most " + str(MAX_BYTES) + " characters")

    def test_diagnostic_decoder_names_the_member_that_repeats(self):
        with self.assertRaises(DiagnosticRefusal) as ctx:
            decode(b'{"a": 1, "b": 2, "a": 3}')
        self.assert_actionable(ctx.exception, "JSON object member name",
                               "expected each key exactly once per object")

    def test_scenario_loader_names_the_pin_and_the_byte_count(self):
        with self.assertRaises(ValueError) as ctx:
            load_scenario(b"{}", "0" * 64, 1024)
        self.assert_actionable(ctx.exception, "pinned input_sha256 '" + "0" * 64 + "'",
                               "expected the 64-hex digest of exactly these bytes")

    def test_can_binding_selector_names_both_arguments(self):
        with self.assertRaises(ValueError) as ctx:
            parse_selector(5, "not-a-bool")
        self.assert_actionable(ctx.exception, "selector is int",
                               "expected a str bus:frame:id selector and a bool fd flag")

    def test_someip_error_code_names_the_field_and_its_range(self):
        with self.assertRaises(ValueError) as ctx:
            response_packet({"error": {"code": 70000}}, 0, 1, 1)
        self.assert_actionable(ctx.exception, "invalid diagnostic error",
                               "expected an object holding a single code in 0..65535")

    def test_projection_identity_names_the_bytes_and_the_pin(self):
        with self.assertRaises(ValueError) as ctx:
            compare_peer(b"", "not-a-pin", b"{}", "not-a-pin")
        self.assert_actionable(ctx.exception, "projection is 0 bytes",
                               "whose sha256 equals the pin")

    def test_capture_integrity_names_the_bound_it_crossed(self):
        with self.assertRaises(ValueError) as ctx:
            inspect_capture(b"", hashlib.sha256(b"").hexdigest())
        self.assert_actionable(ctx.exception, "capture is 0 bytes against the "
                               + str(MAX_CAPTURE) + " bound", "expected bytes of 1..")

    def test_p01_operation_lists_the_operations_it_accepts(self):
        with self.assertRaises(ValueError) as ctx:
            validate_operation("jump", {})
        self.assert_actionable(ctx.exception, "operation 'jump'",
                               "expected one of ('step', 'native_stimulus', 'inject_fault', "
                               "'restore_fault', 'stop') and a dict of arguments")

    def test_p01_cli_duplicate_member_names_the_field(self):
        with self.assertRaises(ValueError) as ctx:
            decode_request(b'{"session_id": "s", "session_id": "t"}')
        self.assert_actionable(ctx.exception, "request member 'session_id'",
                               "expected each key once per request")

    def test_topology_inventory_names_the_row_count_and_the_limit(self):
        with self.assertRaises(ValueError) as ctx:
            indexed([], 4)
        self.assert_actionable(ctx.exception, "inventory rows are list of 0",
                               "expected a list of 1..4 rows")


if __name__ == "__main__":
    unittest.main()
