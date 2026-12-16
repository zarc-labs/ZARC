"""Exercise real capture readers and file-subscription provenance boundaries."""
# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from engineering.simulation.provider import MAX_CAPTURE, ROLES, read_capture
from engineering.simulation.telemetry import events
from engineering.simulation.multi_telemetry import PAGE, stream


def capture(role):
    lines = [f"ZARC-VEH READY {role}"]
    if role == "gateway":
        lines.append("ZARC-VEH REJECT gateway malformed")
    lines.extend(f"ZARC-VEH {role} {i} {100+i*10} {b} {50 if role == 'body' and b else 0}"
                 for i, b in enumerate((0, 1, 0)))
    lines.append(f"ZARC-VEH DONE {role}")
    return ("\n".join(lines) + "\n").encode()


class CaptureProvenanceTests(unittest.TestCase):
    def test_following_existing_capture_is_replay(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "body.uart"
            path.write_bytes(capture("body"))
            for follow in (False, True):
                rows = list(events(path, follow))
                self.assertEqual({row["mode"] for row in rows}, {"RECORDED_REPLAY"})
                self.assertEqual({row["source_authentication"] for row in rows}, {"NOT ASSERTED"})

    def test_new_file_and_empty_file_are_followed_not_authenticated(self):
        with TemporaryDirectory() as temp:
            for initially_empty in (False, True):
                path = Path(temp) / f"body-{initially_empty}.uart"
                if initially_empty:
                    path.touch()
                subscription = events(path, True)
                path.write_bytes(capture("body"))
                rows = list(subscription)
                self.assertEqual({row["mode"] for row in rows}, {"LIVE_CAPTURE"})
                self.assertEqual({row["source_authentication"] for row in rows}, {"NOT ASSERTED"})

    def test_partial_existing_file_remains_historical_after_append(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "body.uart"
            raw = capture("body")
            path.write_bytes(raw[:40])
            subscription = events(path, True)
            with path.open("ab") as target:
                target.write(raw[40:])
            self.assertEqual({row["mode"] for row in subscription}, {"RECORDED_REPLAY"})

    def test_multi_role_mode_is_independent(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "body.uart").write_bytes(capture("body"))
            (root / "observer.uart").touch()
            subscription = stream(root, "baseline", True, idle_timeout=1)
            for role in ROLES:
                (root / f"{role}.uart").write_bytes(capture(role))
            rows = list(subscription)
            self.assertEqual(len([row for row in rows if row["observation"] is not None]), 12)
            for role in ROLES:
                role_rows = [row for row in rows if row["role"] == role]
                self.assertEqual({row["mode"] for row in role_rows},
                                 {"RECORDED_REPLAY" if role == "body" else "LIVE_CAPTURE"})
                self.assertEqual({row["source_authentication"] for row in role_rows}, {"NOT ASSERTED"})

    def test_inline_script_preserves_javascript_newline_escapes(self):
        self.assertIn(r"'\nsequence '", PAGE)
        self.assertNotIn("'\nsequence '", PAGE)
        self.assertIn("Historical; live state unavailable", PAGE)

    @unittest.skipIf(sys.platform == 'win32', 'symlink privilege required on Windows')
    def test_capture_size_bound_and_symbolic_link(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "capture"
            path.write_bytes(b"a" * MAX_CAPTURE)
            self.assertEqual(len(read_capture(path)), MAX_CAPTURE)
            with path.open("ab") as target:
                target.write(b"b")
            with self.assertRaises(ValueError):
                read_capture(path)
            alias = Path(temp) / "alias"
            alias.symlink_to(path)
            with self.assertRaises(ValueError):
                read_capture(alias)

if __name__ == "__main__":
    unittest.main()
