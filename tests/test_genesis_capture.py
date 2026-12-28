# SPDX-License-Identifier: Apache-2.0
"""Contract tests for the retained Genesis central-observation inspector.

The inspector consumes retained capture bytes only. Nothing here runs Renode,
robot, a guest, or any network; every artefact is a synthetic byte stream built
in-test. A MISSING artefact (absent/symlinked/oversized file) is refused and is
asserted separately from content checks. No test in this module represents
executed native evidence; the module itself always reports acceptance NOT RUN.
"""
import contextlib
import hashlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from engineering.integration.oaif import edition6_capture_projection as projection  # noqa: E402
from engineering.simulation import genesis_capture as gc  # noqa: E402

PREFIX = gc.PREFIX
ZONE_ROLES = ("front-left", "front-right", "rear-left", "rear-right", "cabin")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def ready_line():
    return PREFIX + "READY zones=5"


def round_lines(seq, buttons, unavailable=(), no_ack=(), ack_style="ACK"):
    """One protocol-conformant round.

    buttons maps zone 1..5 to 0/1 for zones that reported; unavailable lists
    zones whose line is UNAVAILABLE; no_ack lists zones whose disposition is
    recorded as NO_ACK instead of ACK. Cabin (zone 5) mirrors the declared
    warning bit; other zones mirror their own button value; an incomplete round
    commands no LED.
    """
    lines = []
    for zone in range(1, 6):
        if zone in unavailable:
            lines.append(f"{PREFIX}UNAVAILABLE seq={seq} zone={zone}")
        else:
            lines.append(f"{PREFIX}SAMPLE seq={seq} zone={zone} value={buttons[zone]}")
    complete = not unavailable
    warning = int(complete and (buttons.get(1, 0) or buttons.get(2, 0)))
    for zone in range(1, 6):
        if zone in unavailable:
            continue
        led = (warning if zone == 5 else buttons[zone]) if complete else 0
        kind = "NO_ACK" if (ack_style == "NO_ACK" or zone in no_ack) else "ACK"
        lines.append(f"{PREFIX}{kind} seq={seq} zone={zone} led={led}")
    lines.append(f"{PREFIX}ROUND seq={seq} complete={int(complete)} warning={int(warning)}")
    return lines


def build_capture(round_specs=(({1: 0, 2: 0, 3: 0, 4: 0, 5: 0},),), extra=()):
    """round_specs: iterables of (buttons, kwargs) or plain buttons dicts."""
    lines = [ready_line()]
    for seq, spec in enumerate(round_specs, 1):
        buttons = spec[0] if isinstance(spec, tuple) else spec
        kwargs = spec[1] if isinstance(spec, tuple) and len(spec) > 1 else {}
        lines.extend(round_lines(seq, buttons, **kwargs))
    lines.extend(extra)
    return ("\n".join(lines) + "\n").encode("ascii")


def one_round(**kwargs):
    buttons = kwargs.pop("buttons", {1: 0, 2: 0, 3: 0, 4: 0, 5: 0})
    return build_capture([(buttons, kwargs)])


class InspectionTests(unittest.TestCase):
    def _inspect(self, raw):
        return gc.inspect(raw, sha(raw))

    def test_valid_capture_reports_retained_rounds_in_order(self):
        raw = build_capture([
            ({1: 0, 2: 0, 3: 1, 4: 0, 5: 0},),
            ({1: 1, 2: 0, 3: 0, 4: 1, 5: 0},),
            ({1: 0, 2: 1, 3: 0, 4: 0, 5: 0}, {"no_ack": {3}}),
        ])
        result = self._inspect(raw)
        self.assertEqual(result["schema"], "zarc.genesis-native-capture/1")
        self.assertEqual(result["completed_rounds"], 3)
        self.assertEqual([r["sequence"] for r in result["rounds"]], [1, 2, 3])
        self.assertEqual(result["trailing_round_incomplete"], False)
        self.assertEqual(result["capture_sha256"], sha(raw))
        for row in result["rounds"]:
            self.assertEqual([z["id"] for z in row["zones"]], list(ZONE_ROLES))
        # Warning derives from the front-zone buttons retained in the artefact.
        self.assertEqual([r["warning"] for r in result["rounds"]], [False, True, True])
        self.assertEqual(result["rounds"][0]["all_zones_observed"], True)
        third = result["rounds"][2]["zones"][2]
        self.assertEqual(third["led"], {"command": 0, "acknowledged": False})

    def test_reinspection_is_idempotent(self):
        raw = one_round()
        first = self._inspect(raw)
        second = self._inspect(raw)
        self.assertEqual(first, second)
        # Result must survive strict JSON round-tripping (no NaN/Inf smuggling).
        self.assertEqual(json.loads(json.dumps(first, sort_keys=True, allow_nan=False)), first)

    def test_absent_or_empty_bytes_refused(self):
        for empty in (b"", bytearray(b""), "not-bytes"):
            with self.assertRaises(ValueError):
                gc.inspect(empty, sha(b""))
        with self.assertRaises(ValueError):
            gc.inspect(None, sha(b""))

    def test_digest_guard_refuses_foreign_and_mismatched(self):
        good = one_round()
        tampered = good.replace(b"complete=1", b"complete=0")
        with self.assertRaisesRegex(ValueError, "digest"):
            gc.inspect(tampered, sha(good))          # bytes do not match claimed digest
        with self.assertRaisesRegex(ValueError, "digest"):
            gc.inspect(good, sha(tampered))          # claimed digest is of other bytes
        with self.assertRaises(ValueError):
            gc.inspect(good, "z" * 64)               # malformed digest claim
        self.assertEqual(self._inspect(good)["completed_rounds"], 1)  # positive control

    def test_missing_boot_marker_and_ordering_refused(self):
        body = ("\n".join(round_lines(1, {1: 0, 2: 0, 3: 0, 4: 0, 5: 0})) + "\n").encode()
        with self.assertRaisesRegex(ValueError, "before central boot marker"):
            self._inspect(body)
        # No boot marker and no observations at all must still be refused, not vacuous.
        with self.assertRaisesRegex(ValueError, "central boot marker absent"):
            self._inspect(b"noise line\nmore noise\n")
        # Round 2 recorded with sequence 1 (stale) is out of order.
        stale = (ready_line() + "\n" + "\n".join(
            round_lines(1, {1: 0, 2: 0, 3: 0, 4: 0, 5: 0})[:2]) + "\n").encode()
        stale_full = (ready_line() + "\n" + "\n".join(
            round_lines(2, {1: 0, 2: 0, 3: 0, 4: 0, 5: 0})) + "\n").encode()
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            self._inspect(stale_full)
        self.assertEqual(self._inspect(stale)["trailing_round_incomplete"], True)

    def test_duplicate_ready_marker_refused(self):
        raw = (ready_line() + "\n" + ready_line() + "\n").encode()
        with self.assertRaisesRegex(ValueError, "duplicate central boot marker"):
            self._inspect(raw)

    def test_duplicate_zone_sample_refused(self):
        raw = (ready_line() + "\n"
               + f"{PREFIX}SAMPLE seq=1 zone=2 value=1\n"
               + f"{PREFIX}SAMPLE seq=1 zone=2 value=0\n").encode()
        with self.assertRaisesRegex(ValueError, "out-of-order or duplicate"):
            self._inspect(raw)

    def test_incomplete_round_summary_refused(self):
        raw = (ready_line() + "\n"
               + f"{PREFIX}SAMPLE seq=1 zone=1 value=0\n"
               + f"{PREFIX}SAMPLE seq=1 zone=2 value=0\n"
               + f"{PREFIX}SAMPLE seq=1 zone=3 value=0\n"
               + f"{PREFIX}ROUND seq=1 complete=1 warning=0\n").encode()
        with self.assertRaisesRegex(ValueError, "incomplete round"):
            self._inspect(raw)

    def test_missing_ack_disposition_refused(self):
        lines = round_lines(1, {1: 0, 2: 0, 3: 0, 4: 0, 5: 0})
        del lines[6]  # drop the ACK for zone 2 (five samples then five acks)
        raw = (ready_line() + "\n" + "\n".join(lines) + "\n").encode()
        with self.assertRaisesRegex(ValueError, "missing acknowledgement disposition"):
            self._inspect(raw)

    def test_round_flag_contradiction_refused(self):
        lines = round_lines(1, {1: 0, 2: 0, 3: 0, 4: 0, 5: 0})
        honest = (ready_line() + "\n" + "\n".join(lines) + "\n").encode()
        self.assertEqual(self._inspect(honest)["rounds"][0]["warning"], False)
        lied = honest.replace(b"ROUND seq=1 complete=1 warning=0",
                              b"ROUND seq=1 complete=1 warning=1")
        with self.assertRaisesRegex(ValueError, "contradicted samples"):
            self._inspect(lied)
        lied2 = honest.replace(b"complete=1", b"complete=0")
        with self.assertRaisesRegex(ValueError, "contradicted samples"):
            self._inspect(lied2)

    def test_led_contradicting_bench_logic_refused(self):
        buttons = {1: 0, 2: 0, 3: 1, 4: 0, 5: 0}
        honest = one_round(buttons=buttons)
        self._inspect(honest)  # positive control
        flipped = honest.replace(b"ACK seq=1 zone=3 led=1", b"ACK seq=1 zone=3 led=0")
        with self.assertRaisesRegex(ValueError, "contradicted declared bench logic"):
            self._inspect(flipped)
        # Cabin LED must equal the warning bit, not its own button value.
        warn_buttons = {1: 1, 2: 0, 3: 0, 4: 0, 5: 0}
        honest_warn = one_round(buttons=warn_buttons)
        bad_cabin = honest_warn.replace(b"ACK seq=1 zone=5 led=1", b"ACK seq=1 zone=5 led=0")
        with self.assertRaisesRegex(ValueError, "contradicted declared bench logic"):
            self._inspect(bad_cabin)
        self.assertEqual(self._inspect(honest_warn)["rounds"][0]["warning"], True)

    def test_unavailable_zones_recorded_not_invented(self):
        buttons = {1: 0, 2: 0, 4: 0, 5: 0}
        raw = one_round(buttons=buttons, unavailable={3})
        result = self._inspect(raw)
        row = result["rounds"][0]
        self.assertEqual(row["all_zones_observed"], False)
        self.assertEqual(row["warning"], False)
        zone3 = row["zones"][2]
        self.assertIsNone(zone3["button"])
        self.assertEqual(zone3["quality"], "unavailable")
        self.assertIsNone(zone3["led"])
        self.assertEqual(row["zones"][0]["quality"], "valid")
        # An ACK for an unavailable zone is refused.
        smuggled = raw.replace(f"{PREFIX}UNAVAILABLE seq=1 zone=3".encode(),
                               f"{PREFIX}ACK seq=1 zone=3 led=0".encode())
        with self.assertRaises(ValueError):
            self._inspect(smuggled)

    def test_unrecognized_and_non_ascii_records_refused(self):
        bad = (ready_line() + "\n" + PREFIX + "TELEMETRY 42\n").encode()
        with self.assertRaisesRegex(ValueError, "unrecognized Genesis observation"):
            self._inspect(bad)
        non_ascii = (ready_line() + "\n" + PREFIX + "SAMPLE seq=1 zone=1 value=\u00e9\n").encode("utf-8")
        with self.assertRaises(ValueError):  # UnicodeDecodeError is a ValueError
            self._inspect(non_ascii)

    def test_line_bound_pair(self):
        pad_ok = ("z" * gc.MAX_LINE + "\n").encode()
        raw = pad_ok + one_round()
        self.assertEqual(self._inspect(raw)["completed_rounds"], 1)
        raw_over = ("z" * (gc.MAX_LINE + 1) + "\n").encode() + one_round()
        with self.assertRaisesRegex(ValueError, "line exceeds bound"):
            self._inspect(raw_over)

    def test_capture_size_bound_pair(self):
        base = one_round()
        fill = b"z" * 4096 + b"\n"
        k = (gc.MAX_CAPTURE - len(base)) // (4096 + 1)
        exact = fill * k
        pad = gc.MAX_CAPTURE - len(base) - len(exact)
        exact = fill * k + b"z" * (pad - 1) + b"\n" if pad > 0 else fill * k
        self.assertEqual(len(exact) + len(base), gc.MAX_CAPTURE)
        self.assertEqual(self._inspect(exact + base)["completed_rounds"], 1)  # boundary accepted
        with self.assertRaisesRegex(ValueError, "capture size"):
            self._inspect(b"z" + exact + base)  # one byte past the bound

    def test_round_bound_pair(self):
        specs = [({1: 0, 2: 0, 3: 0, 4: 0, 5: 0},) for _ in range(gc.MAX_ROUNDS)]
        raw = build_capture(specs)
        self.assertEqual(self._inspect(raw)["completed_rounds"], gc.MAX_ROUNDS)
        with self.assertRaisesRegex(ValueError, "capture round limit exceeded"):
            self._inspect(build_capture(specs + [({1: 0, 2: 0, 3: 0, 4: 0, 5: 0},)]))

    def test_trailing_partial_round_flagged(self):
        raw = (ready_line() + "\n"
               + "\n".join(round_lines(1, {1: 0, 2: 0, 3: 0, 4: 0, 5: 0})) + "\n"
               + f"{PREFIX}SAMPLE seq=2 zone=1 value=1\n").encode()
        result = self._inspect(raw)
        self.assertEqual(result["completed_rounds"], 1)
        self.assertTrue(result["trailing_round_incomplete"])

    def test_no_claim_fields(self):
        # Governance lock: an inspection never claims acceptance, authenticity or
        # independent GPIO readback, even for a perfectly formed capture.
        result = self._inspect(one_round())
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["producer_authenticity"], "NOT_ESTABLISHED")
        self.assertEqual(result["observed_scope"],
                         "CAPTURED_CENTRAL_UDP_REPORTS_NOT_INDEPENDENT_GPIO_READBACK")
        self.assertEqual(result["clock_order"], "SEQUENCE_ONLY")

    def test_boot_marker_only_capture_is_accepted_as_zero_rounds(self):
        # FINDING (documented behaviour, not asserted as evidence): a retained
        # artefact that contains nothing but the boot marker passes inspection
        # with zero rounds; consumers must gate on completed_rounds themselves.
        raw = (ready_line() + "\n").encode()
        result = self._inspect(raw)
        self.assertEqual(result["completed_rounds"], 0)
        self.assertEqual(result["rounds"], [])
        self.assertEqual(result["acceptance"], "NOT RUN")


class CliTests(unittest.TestCase):
    def _run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        old = sys.argv
        sys.argv = ["genesis_capture"] + argv
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = gc.main()
        finally:
            sys.argv = old
        return code, out.getvalue(), err.getvalue()

    def test_missing_capture_refused(self):
        with TemporaryDirectory() as td:
            code, out, err = self._run_main(["--capture", str(Path(td) / "absent.bin"),
                                             "--sha256", sha(b"")])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("refused", err)

    def test_directory_and_symlink_refused(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            (root / "dir.bin").mkdir()
            code, _, err = self._run_main(["--capture", str(root / "dir.bin"),
                                           "--sha256", sha(b"")])
            self.assertEqual(code, 2)
            self.assertIn("regular capture required", err)
            raw = one_round()
            target = root / "real.bin"
            target.write_bytes(raw)
            link = root / "link.bin"
            try:
                os.symlink(target, link)
            except (OSError, NotImplementedError):
                self.skipTest("symlink privilege unavailable on this host")
            code, _, err = self._run_main(["--capture", str(link), "--sha256", sha(raw)])
            self.assertEqual(code, 2)
            self.assertIn("regular capture required", err)

    def test_cli_happy_path_and_digest_refusal(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "capture.bin"
            raw = build_capture([({1: 0, 2: 0, 3: 0, 4: 0, 5: 0},),
                                 ({1: 1, 2: 0, 3: 0, 4: 0, 5: 0},)])
            path.write_bytes(raw)
            code, out, err = self._run_main(["--capture", str(path), "--sha256", sha(raw)])
            self.assertEqual(code, 0, err)
            payload = json.loads(out)
            self.assertEqual(payload["completed_rounds"], 2)
            self.assertEqual(payload["capture_sha256"], sha(raw))
            code, out, err = self._run_main(["--capture", str(path), "--sha256", sha(b"other")])
            self.assertEqual(code, 2)
            self.assertIn("digest", err)

    def test_cli_oversized_capture_refused(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "big.bin"
            payload = b"z" * (gc.MAX_CAPTURE + 1)
            path.write_bytes(payload)
            code, _, err = self._run_main(["--capture", str(path), "--sha256", sha(payload)])
            self.assertEqual(code, 2)
            self.assertIn("capture size", err)


class WarningProjectionTests(unittest.TestCase):
    class Bundle:
        contract_digest = "sha256:" + "a" * 64

        def __init__(self):
            self.validated = []

        def member(self, name):
            return {"kind": "event", "type": "bool", "unit": "1",
                    "meaning": "simulated-obstacle-warning"}

        def validate_member_value(self, name, value, *, purpose, quality):
            self.validated.append((name, value, purpose, quality))
            if type(value) is not bool:
                raise ValueError("boolean required")

    def test_only_complete_rounds_become_warning_events(self):
        raw = build_capture([
            ({1: 1, 2: 0, 3: 0, 4: 0, 5: 0},),
            ({1: 0, 2: 0, 3: 0, 4: 0, 5: 0}, {"unavailable": {3}}),
            ({1: 0, 2: 0, 3: 0, 4: 0, 5: 0},),
        ])
        bundle = self.Bundle()
        result = projection.project_warning(raw, sha(raw), bundle, bundle.contract_digest, gc.inspect)
        self.assertEqual([e["sequence"] for e in result["events"]], [1, 3])
        self.assertEqual([e["value"] for e in result["events"]], [True, False])
        self.assertEqual(result["refused"], [{"sequence": 2, "reason": "INCOMPLETE_ROUND"}])
        self.assertEqual(bundle.validated, [
            ("warning", True, "payload", "valid"), ("warning", False, "payload", "valid")])
        self.assertEqual(result["producer_authenticity"], "NOT_ESTABLISHED")

    def test_rejects_mismatched_contract_and_capture_pins(self):
        raw = one_round()
        bundle = self.Bundle()
        with self.assertRaisesRegex(ValueError, "contract pin mismatch"):
            projection.project_warning(raw, sha(raw), bundle, "sha256:" + "b" * 64, gc.inspect)
        with self.assertRaisesRegex(ValueError, "capture digest mismatch"):
            projection.project_warning(raw, "b" * 64, bundle, bundle.contract_digest, gc.inspect)
        self.assertEqual(bundle.validated, [])


if __name__ == "__main__":
    unittest.main()
