"""Every verification report must be pinned, and the pin check must actually bite."""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from engineering.tooling.verification.check_verification_commit_pins import (
    EXEMPTIONS,
    PIN_MARKER,
    main,
    pin_of,
    reports,
    stale_exemptions,
    unpinned,
)

REPO = Path(__file__).resolve().parents[1]


def staged(reports_written):
    """A minimal repository-shaped tree: docs/verification plus the named reports.

    The generator-owned exempt report is always present, because an exemption whose
    file has gone is itself a failure and the cases below are about pins.
    """
    directory = tempfile.TemporaryDirectory()
    root = Path(directory.name)
    (root / "docs" / "verification").mkdir(parents=True)
    staged_map = {"test-command-map.md": "# Test and command map\n\nGenerated.\n"}
    for relative, body in {**staged_map, **reports_written}.items():
        target = root / "docs" / "verification" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    return root, directory


class VerificationCommitPinTests(unittest.TestCase):
    def test_the_repository_as_committed_passes_the_check(self):
        self.assertEqual(main(["--root", str(REPO)]), 0)

    def test_a_new_unpinned_report_fails_the_check_and_is_named(self):
        root, directory = staged({"new-findings.md": "# New findings\n\nAll good.\n"})
        self.addCleanup(directory.cleanup)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main(["--root", str(root)])
        self.assertEqual(status, 1)
        self.assertIn("unpinned report: docs/verification/new-findings.md", err.getvalue())

    def test_the_same_report_passes_once_it_is_pinned(self):
        root, directory = staged({"new-findings.md": "# New findings\n\n" +
                                  PIN_MARKER + "a" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--root", str(root)]), 0)
        self.assertEqual(pin_of(root / "docs" / "verification" / "new-findings.md"), "a" * 40)

    def test_a_short_or_malformed_marker_is_not_a_pin(self):
        for marker in ("Commit pin: abc123", "Commit pin: " + "g" * 40,
                       "Commit-pin: " + "a" * 40, "revision " + "a" * 40 + " mentioned"):
            with self.subTest(marker=marker):
                root, directory = staged({"one.md": "# One\n\n" + marker + "\n"})
                self.addCleanup(directory.cleanup)
                self.assertEqual(unpinned(root), ["docs/verification/one.md"])

    def test_a_pin_may_be_anywhere_in_the_report_but_a_bare_hash_does_not_count(self):
        # The 12 previously "pinned" reports quoted ids inline; the marker is what the
        # check requires, so an inline id alone is still an unpinned report.
        root, directory = staged({"inline.md": "# Inline\n\n" + "b" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        self.assertEqual(unpinned(root), ["docs/verification/inline.md"])

    def test_the_only_exempt_report_is_generator_owned_and_exact(self):
        self.assertEqual(list(EXEMPTIONS), ["docs/verification/test-command-map.md"])
        self.assertTrue(any(name in generator for name in ("generate_test_command_map",)
                            for generator in EXEMPTIONS.values()))
        root, directory = staged({"subdir/deep.md": "# Deep\n\nx\n"})
        self.addCleanup(directory.cleanup)
        # Nesting is covered: a report in a subdirectory is still a report.
        self.assertEqual(unpinned(root), ["docs/verification/subdir/deep.md"])

    def test_an_exemption_that_no_longer_names_a_file_is_a_failure(self):
        directory = tempfile.TemporaryDirectory()
        root = Path(directory.name)
        (root / "docs" / "verification").mkdir(parents=True)
        (root / "docs" / "verification" / "a.md").write_text(
            "# A\n\n" + PIN_MARKER + "c" * 40 + "\n", encoding="utf-8")
        self.addCleanup(directory.cleanup)
        self.assertEqual(stale_exemptions(root), ["docs/verification/test-command-map.md"])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(["--root", str(root)]), 1)
        self.assertIn("exemption without a file", err.getvalue())

    def test_resolve_rejects_a_pin_that_is_not_a_commit_object(self):
        root, directory = staged({"a.md": "# A\n\n" + PIN_MARKER + "f" * 40 + "\n"})
        self.addCleanup(directory.cleanup)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--root", str(root), "--resolve"]), 1)

    def test_the_check_sees_every_committed_report_and_exemption_is_not_a_loophole(self):
        committed = {path.relative_to(REPO).as_posix() for path in reports(REPO)}
        self.assertGreaterEqual(len(committed), 25)
        self.assertTrue(committed - set(EXEMPTIONS))
        self.assertEqual(sorted(unpinned(REPO)), [])


if __name__ == "__main__":
    unittest.main()
