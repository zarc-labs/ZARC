# SPDX-License-Identifier: Apache-2.0
"""Exercise the shared forwarding seam every GENESIS/OAIF tooling wrapper runs on.

`engineering.tooling.module_forward.forward` is the seam between catalogued thin
wrappers (e.g. `engineering.tooling.simulation.genesis_capture`) and the product
modules whose `argparse` front ends actually run. The wrapper promises exactly three
observable things, and this file pins all three: only `-h/--help` is claimed by the
wrapper parser, every other token reaches the target in its original order, and the
exit code a wrapper reports is the target's own (an outcome that is neither `None`
nor an `int` is refused as `1`). The real-seam case calls the catalogued wrapper
itself, so the promise is checked against a shipped target, not only a stand-in.
No subprocess, no filesystem writes, no network: the seam is in-process by design.
"""
import argparse
import contextlib
import io
import sys
import unittest

from engineering.tooling import module_forward

TARGET = "engineering.simulation.some_target"


def wrapper_parser(extra_options=()):
    """Build the wrapper front end the catalogued modules build: `-h/--help` claimed,
    auto-help disabled so the forwarded target parser is the one that prints."""
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("-h", "--help", action="store_true")
    for flag in extra_options:
        parser.add_argument(flag, action="store_true")
    return parser


class RecordingHandler:
    """Stand-in for a target module's `main`: records the argv it saw, then behaves."""

    def __init__(self, outcome=None, raises=None):
        self.outcome = outcome
        self.raises = raises
        self.seen_argv = None
        self.calls = 0

    def __call__(self):
        self.calls += 1
        self.seen_argv = list(sys.argv)
        if self.raises is not None:
            raise self.raises
        return self.outcome


class ModuleForwardTests(unittest.TestCase):
    def test_none_outcome_reports_zero(self):
        handler = RecordingHandler(outcome=None)
        self.assertEqual(module_forward.forward(TARGET, [], handler, wrapper_parser()), 0)
        self.assertEqual(handler.calls, 1)

    def test_integer_outcome_passes_through_verbatim(self):
        for code in (0, 1, 2, 3, 7, 130):
            with self.subTest(code=code):
                handler = RecordingHandler(outcome=code)
                self.assertEqual(module_forward.forward(TARGET, [], handler,
                                                         wrapper_parser()), code)

    def test_non_integer_outcome_is_refused_as_one(self):
        for outcome in ("ok", [0], 1.0, object()):
            with self.subTest(outcome=type(outcome).__name__):
                handler = RecordingHandler(outcome=outcome)
                self.assertEqual(module_forward.forward(TARGET, [], handler,
                                                         wrapper_parser()), 1)

    def test_system_exit_integer_code_is_normalised_to_that_exit(self):
        handler = RecordingHandler(raises=SystemExit(2))
        self.assertEqual(module_forward.forward(TARGET, [], handler, wrapper_parser()), 2)

    def test_system_exit_without_a_code_reports_zero(self):
        for request in (SystemExit(), SystemExit(None)):
            with self.subTest(request=repr(request)):
                handler = RecordingHandler(raises=request)
                self.assertEqual(module_forward.forward(TARGET, [], handler,
                                                         wrapper_parser()), 0)

    def test_system_exit_with_a_string_code_is_refused_as_one(self):
        # argparse exits with integer codes; a string code means a module raised its
        # own SystemExit, and a wrapper must not launder it into a success or crash.
        handler = RecordingHandler(raises=SystemExit("usage error"))
        self.assertEqual(module_forward.forward(TARGET, [], handler, wrapper_parser()), 1)

    def test_target_sees_target_name_and_original_token_order(self):
        tokens = ["--capture", "run.bin", "--sha256", "a" * 64, "--verbose"]
        handler = RecordingHandler(outcome=0)
        self.assertEqual(module_forward.forward(TARGET, tokens, handler,
                                                wrapper_parser()), 0)
        self.assertEqual(handler.seen_argv, [TARGET, *tokens])

    def test_argv_none_forwards_the_process_argv(self):
        saved = sys.argv
        sys.argv = [sys.argv[0], "--only-process", "-x"]
        try:
            handler = RecordingHandler(outcome=0)
            self.assertEqual(module_forward.forward(TARGET, None, handler,
                                                    wrapper_parser()), 0)
            self.assertEqual(handler.seen_argv, [TARGET, "--only-process", "-x"])
        finally:
            sys.argv = saved

    def test_help_token_is_claimed_here_and_forwarded_as_the_only_token(self):
        for flag in ("-h", "--help"):
            with self.subTest(flag=flag):
                handler = RecordingHandler(outcome=0)
                self.assertEqual(module_forward.forward(
                    TARGET, [flag, "--capture", "ignored.bin"], handler,
                    wrapper_parser()), 0)
                self.assertEqual(handler.seen_argv, [TARGET, "-h"])

    def test_wrapper_declared_options_are_still_forwarded_verbatim(self):
        # parse_known_args may consume a declared option from the wrapper's view;
        # the seam forwards the caller's original list, so the target still sees it.
        handler = RecordingHandler(outcome=0)
        self.assertEqual(module_forward.forward(
            TARGET, ["--tag", "-z"], handler, wrapper_parser(extra_options=["--tag"])), 0)
        self.assertEqual(handler.seen_argv, [TARGET, "--tag", "-z"])

    def test_unclaimed_long_option_is_forwarded_unchanged(self):
        handler = RecordingHandler(outcome=0)
        module_forward.forward(TARGET, ["--not-a-wrapper-option"], handler,
                               wrapper_parser())
        self.assertEqual(handler.seen_argv, [TARGET, "--not-a-wrapper-option"])

    def test_process_argv_is_restored_after_every_outcome(self):
        for outcome, raises in ((0, None), (None, None), ("str", None), (None, SystemExit(2))):
            with self.subTest(kind="raise" if raises else "return"):
                saved = list(sys.argv)
                module_forward.forward(TARGET, ["--a", "-b"],
                                       RecordingHandler(outcome=outcome, raises=raises),
                                       wrapper_parser())
                self.assertEqual(sys.argv, saved)

    def test_process_argv_is_restored_when_the_handler_crashes(self):
        saved = list(sys.argv)
        with self.assertRaises(RuntimeError):
            module_forward.forward(TARGET, ["--boom"],
                                   RecordingHandler(raises=RuntimeError("crash")),
                                   wrapper_parser())
        self.assertEqual(sys.argv, saved)

    def test_real_wrapper_help_prints_the_targets_own_usage(self):
        from engineering.tooling.simulation import genesis_capture
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = genesis_capture.main(["--help"])
        self.assertEqual(code, 0)
        printed = stdout.getvalue()
        self.assertNotIn("Forwards every argument", printed,
                         "the wrapper's own description leaked into the help text")
        self.assertIn("--capture", printed)
        self.assertIn("--sha256", printed)

    def test_real_wrapper_reports_exit_two_for_the_targets_usage_error(self):
        # The catalogued wrapper keeps the target's refusal verbatim: missing
        # required options exit 2 and print the target module's own error line.
        from engineering.tooling.simulation import genesis_capture
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = genesis_capture.main([])
        self.assertEqual(code, 2)
        self.assertIn("engineering.simulation.genesis_capture: error:", stderr.getvalue())
        self.assertIn("--capture", stderr.getvalue())

    def test_real_wrapper_forwards_tokens_to_the_target_parser(self):
        # A missing capture file is refused by the target's own checks with its own
        # message; the seam contributes no token of its own and hands back exit 2.
        from engineering.tooling.simulation import genesis_capture
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = genesis_capture.main(["--capture", "missing-file.bin",
                                         "--sha256", "b" * 64])
        self.assertEqual(code, 2)
        self.assertIn("Genesis native capture refused", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
