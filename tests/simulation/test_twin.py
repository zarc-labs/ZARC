# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from simulation.renode.twin import compare, parse, render

RAW=b"ZARC-TWIN READY\nZARC-TWIN 0 200 0 0 32768 0\nZARC-TWIN 1 220 1 1 32768 50\nZARC-TWIN 2 240 0 0 32768 0\n"

class TwinTests(unittest.TestCase):
    def test_replay(self):
        record=compare(parse(RAW),parse(RAW))
        self.assertEqual(record["logical_state_replay"],"MATCH")
        self.assertEqual(record["exact_timing_replay"],"NOT ASSERTED")
        self.assertEqual(record["first"]["acceptance"],"NOT RUN")
        self.assertIn("device uptime",render(record))

    def test_render_preserves_json_markup_characters(self):
        record = compare(parse(RAW), parse(RAW))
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
