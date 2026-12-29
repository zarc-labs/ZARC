# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from simulation.renode.twin import compare, parse, render

RAW=b"ZARC-TWIN READY\nZARC-TWIN 0 200 0 0 32768 0\nZARC-TWIN 1 220 1 1 32768 50\nZARC-TWIN 2 240 0 0 32768 0\n"
# A second retained capture of the same bench sequence: the state projection `parse` pins
# (sequence, button, led, adc, duty) is identical, and every device uptime differs. Two
# operands that both parse can never disagree on state, so a byte-distinct capture is the
# most a second UART fixture can contribute here -- see
# test_compare_discrimates_a_state_divergence for the branch that needs record-level
# divergence to be reachable at all.
RAW_B=b"ZARC-TWIN READY\nZARC-TWIN 0 205 0 0 32768 0\nZARC-TWIN 1 231 1 1 32768 50\nZARC-TWIN 2 258 0 0 32768 0\n"

class TwinTests(unittest.TestCase):
    def test_replay(self):
        first, second = parse(RAW), parse(RAW_B)
        # The operands must genuinely differ, or a MATCH verdict says nothing.
        self.assertNotEqual(RAW, RAW_B)
        self.assertNotEqual(first["uart_sha256"], second["uart_sha256"])
        self.assertNotEqual([e["device_uptime_ms"] for e in first["events"]],
                            [e["device_uptime_ms"] for e in second["events"]])
        record=compare(first,second)
        self.assertEqual(record["logical_state_replay"],"MATCH")
        self.assertEqual(record["exact_timing_replay"],"NOT ASSERTED")
        self.assertEqual(record["first"]["acceptance"],"NOT RUN")
        self.assertIsNot(record["first"], record["second"])
        self.assertEqual(record["first"], first)
        self.assertEqual(record["second"], second)
        self.assertIn("device uptime",render(record))

    def test_compare_discrimates_a_state_divergence(self):
        # compare only inspects the recorded signal values, so the divergence has to be
        # introduced at record level: that is exactly the shape it guards against, two
        # independently produced captures whose recorded states disagree. Under the old
        # compare(parse(RAW), parse(RAW)) call every one of these branches was unreachable
        # and the test could not fail on a parse or state difference.
        base = parse(RAW)
        for label, signal, value in (
                ("button", "Zarc.Bench.Button", False),
                ("green led", "Zarc.Bench.GreenLed", False),
                ("adc raw", "Zarc.Bench.AdcRaw", 32767),
                ("pwm duty", "Zarc.Bench.PwmDuty", 49)):
            diverged = json.loads(json.dumps(base))
            diverged["events"][1]["values"][signal] = value
            with self.subTest(signal=label), self.assertRaisesRegex(
                    ValueError, "state replay mismatch"):
                compare(base, diverged)
        # A dropped event is a state divergence, not a timing one.
        shorter = json.loads(json.dumps(base))
        shorter["events"].pop()
        with self.assertRaisesRegex(ValueError, "state replay mismatch"):
            compare(base, shorter)
        # Only the values discriminate: a re-parsed copy matches, and the distinct-uptime
        # capture matches too, which is why exact_timing_replay stays NOT ASSERTED.
        self.assertEqual(compare(base, json.loads(json.dumps(base)))["logical_state_replay"],
                         "MATCH")

    def test_render_preserves_json_markup_characters(self):
        record = compare(parse(RAW), parse(RAW_B))
        record["first"]["events"][0]["note"] = "<bench> & signal"
        page = render(record)
        embedded = page.split("<script>const events=", 1)[1].split(";\nlet n=", 1)[0]
        self.assertNotIn("<", embedded)
        self.assertNotIn(">", embedded)
        self.assertNotIn("&", embedded)
        self.assertEqual(json.loads(embedded), record["first"]["events"])

    def test_fail_closed(self):
        for raw in [RAW.replace(b"32768",b"32767"), RAW.replace(b"220",b"200"), RAW+b"ZARC-TWIN FAIL io\n", RAW.splitlines()[1], RAW.replace(b"1 220",b"2 220")]:
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                parse(raw)

if __name__ == "__main__":
    unittest.main()
