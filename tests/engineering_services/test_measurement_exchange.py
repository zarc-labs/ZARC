# SPDX-License-Identifier: Apache-2.0
"""Canonical JSON and frontend-profile CSV exchange for measurement data services.

The CSV profile is quoted from ZARC-Studio main ``b60e3241d`` ``lab/measurement.mjs:176-190``:

    const cell=v=>'"'+String(v??'').replaceAll('"','""')+'"';
    const safe=v=>typeof v==='string'&&/^\\s*[=+\\-@]/.test(v)?"'"+v:v;
    const csvRow=values=>values.map(v=>cell(safe(v))).join(',');
    lines=[csvRow(['row','sequence','clockDomain','timeMs','source','quality','value','json']),
           csvRow(['metadata','','','','','','',JSON.stringify(meta)])]
    ... check(exportMeasurementCSV(record)===input,'Noncanonical or inconsistent CSV')

Two properties are therefore load-bearing and tested here: the guard applies **only to strings**
(so ``-5`` stays ``"-5"``), and an import must re-export byte-identically.
"""
import json
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.services.measurement_exchange import (CSV_COLUMNS, decode_json, encode_json,
                                                       export_csv, import_csv,
                                                       validate_recording)
from engineering.services.measurement_streams import SignalStream, signal_key

IDENTITY = {"version": 1, "workspaceId": "ws.zarc-lab", "projectId": "prj.p01",
            "sessionGeneration": 0, "sessionId": "ses.virtual-1",
            "providerId": "prov.zarc.virtual-environment", "mode": "recorded"}
PROVENANCE = {"providerVersion": "4.0.0", "sourceRevision": None, "artifactSha256": None,
              "origin": "Offline recorded dataset supplied by the caller"}
TEMP = {"namespace": "zarc.recorded", "schemaVersion": 1, "localId": "sensor.tempC",
        "sourceId": "hw.adc.3", "clockDomain": "dev.uptime", "type": "integer", "unit": "degC",
        "min": -40, "max": 150, "staleAfterMs": None}
TEMP_KEY = signal_key(TEMP)


def recorded():
    target = SignalStream(IDENTITY, PROVENANCE, [TEMP], evidence_class="recorded", capacity=10)
    target.append_signal(signal_key_value=TEMP_KEY, timestamp_clock_domain="dev.uptime",
                         timestamp_ms=7, quality="valid", value=-5)
    target.append_signal(signal_key_value=TEMP_KEY, timestamp_clock_domain="dev.uptime",
                         timestamp_ms=9, quality="missing", value=None)
    return target


class JsonExchangeTests(unittest.TestCase):
    def test_encoding_is_deterministic_and_key_order_independent(self):
        left = encode_json({"b": 1, "a": [1, 2]})
        right = encode_json({"a": [1, 2], "b": 1})
        self.assertEqual(left, right)
        self.assertEqual(left[0], '{"a":[1,2],"b":1}')

    def test_decoding_matches_the_pinned_fingerprint(self):
        text, digest = encode_json({"x": 1})
        self.assertEqual(digest, sha256_object({"x": 1}))
        self.assertEqual(decode_json(text, expected_sha256=digest), {"x": 1})
        with self.assertRaises(ValueError):
            decode_json(text, expected_sha256="0" * 64)

    def test_invalid_json_is_refused_not_repaired(self):
        with self.assertRaises(ValueError):
            decode_json("{not json")
        with self.assertRaises(ValueError):
            decode_json("[1,2]")

    def test_nonfinite_numbers_cannot_be_encoded(self):
        with self.assertRaises(ValueError):
            encode_json({"x": float("nan")})


class CsvProfileTests(unittest.TestCase):
    def setUp(self):
        self.recording = recorded().as_recording()
        self.text = export_csv(self.recording)
        self.lines = self.text[:-1].split("\n")

    def test_header_is_the_declared_eight_columns(self):
        self.assertEqual(CSV_COLUMNS, ("row", "sequence", "clockDomain", "timeMs", "source",
                                       "quality", "value", "json"))
        self.assertEqual(self.lines[0], '"row","sequence","clockDomain","timeMs","source",'
                                        '"quality","value","json"')

    def test_metadata_row_carries_the_record_without_events(self):
        cells = next(_parse(self.lines[1]))
        self.assertEqual(cells[0], "metadata")
        self.assertEqual(cells[6], "")
        self.assertEqual(json.loads(cells[7]),
                         {key: value for key, value in self.recording.items() if key != "events"})

    def test_every_row_has_exactly_eight_quoted_cells(self):
        self.assertEqual(len(self.lines), 4)
        for line in self.lines:
            self.assertEqual(len(next(_parse(line))), 8)

    def test_integers_render_as_themselves_and_are_not_formula_guarded(self):
        cells = next(_parse(self.lines[2]))
        self.assertEqual(cells[0], "event")
        self.assertEqual(cells[1], "0")
        self.assertEqual(cells[2], "dev.uptime")
        self.assertEqual(cells[3], "7")
        self.assertEqual(cells[4], TEMP_KEY)
        self.assertEqual(cells[5], "valid")
        self.assertEqual(cells[6], "-5")
        self.assertNotIn("'-", self.lines[2])

    def test_missing_sample_keeps_an_empty_cell_not_a_zero(self):
        cells = next(_parse(self.lines[3]))
        self.assertEqual(cells[5], "missing")
        self.assertEqual(cells[6], "")
        self.assertEqual(json.loads(cells[7])["payload"]["value"], None)

    def test_a_text_cell_that_looks_like_a_formula_is_neutralised(self):
        target = SignalStream(IDENTITY, PROVENANCE, [TEMP], evidence_class="recorded", capacity=10)
        target.append_observed_event(kind="runtime", source_id="hw.adc.3", event_id="note-1",
                                     quality="valid", label="=SUM(1+2)",
                                     timestamp_clock_domain="dev.uptime", timestamp_ms=1)
        text = export_csv(target.as_recording())
        self.assertIn('"\'=SUM(1+2)"', text)
        # The guard is a rendering defence only: the JSON column retains the exact original, so a
        # round trip recovers the text as it was observed, not as the spreadsheet saw it.
        self.assertEqual(import_csv(text)["events"][0]["payload"]["label"], "=SUM(1+2)")

    def test_round_trip_is_byte_identical(self):
        self.assertEqual(export_csv(import_csv(self.text)), self.text)
        self.assertEqual(import_csv(self.text), self.recording)

    def test_noncanonical_text_is_refused(self):
        for damaged in (self.text.replace('"-5"', '"5"', 1),
                        self.text.replace('"row"', 'row', 1),
                        self.text.rstrip("\n")):
            with self.assertRaises(ValueError):
                import_csv(damaged)

    def test_trailing_newline_is_part_of_the_profile(self):
        self.assertTrue(self.text.endswith("\n"))
        with self.assertRaises(ValueError):
            import_csv("x\ny")


class RecordingContractTests(unittest.TestCase):
    def setUp(self):
        # A fresh recording per case: ``test_unknown_payload_key_is_refused`` damages the payload in
        # place, so a recording shared across the class would leak the damage into its successors.
        self.recording = recorded().as_recording()

    def test_a_conforming_recording_is_accepted(self):
        accepted = validate_recording(self.recording)
        self.assertEqual(accepted["schema"], "zarc-studio.measurement-recording/1")
        self.assertEqual(len(accepted["events"]), 2)

    def test_loss_accounting_must_be_monotonic(self):
        broken = dict(self.recording, droppedSignals=5, dropped=1)
        with self.assertRaisesRegex(ValueError, "droppedSignals <= dropped"):
            validate_recording(broken)

    def test_partial_retention_must_report_evictions(self):
        broken = dict(self.recording, capacity=1)
        with self.assertRaises(ValueError):
            validate_recording(broken)

    def test_a_gap_in_the_sequence_is_refused(self):
        first, second = self.recording["events"]
        events = [first, dict(second, sequence=second["sequence"] + 1)]
        with self.assertRaisesRegex(ValueError, "gap-free"):
            validate_recording(dict(self.recording, events=events, dropped=0))

    def test_absent_quality_with_a_value_is_refused(self):
        events = [dict(self.recording["events"][0],
                       payload={"schema": "zarc-studio.measurement/1", "signalKey": TEMP_KEY,
                                "quality": "stale", "value": 3})]
        with self.assertRaisesRegex(ValueError, "absent data must stay explicit"):
            validate_recording(dict(self.recording, events=events))

    def test_unknown_payload_key_is_refused(self):
        event = self.recording["events"][0]
        event["payload"]["unit"] = "degC"
        with self.assertRaises(ValueError):
            validate_recording(self.recording)


def _parse(line):
    """Minimal reader used only to inspect our own output cells in the tests above."""
    parts, index, length = [], 0, len(line)
    while index < length:
        assert line[index] == '"', line
        index += 1
        cell = ""
        closed = False
        while index < length:
            char = line[index]
            index += 1
            if char != '"':
                cell += char
                continue
            if index < length and line[index] == '"':
                cell += '"'
                index += 1
                continue
            closed = True
            break
        assert closed, line
        parts.append(cell)
        if index == length:
            break
        assert line[index] == "," and index + 1 < length, line
        index += 1
    yield parts


if __name__ == "__main__":
    unittest.main()
