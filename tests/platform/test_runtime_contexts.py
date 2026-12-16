# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.platform.runtime_contexts import MAX_CONTEXTS, reconcile_contexts


class RuntimeContextsTests(unittest.TestCase):
    def setUp(self):
        self.build = "a" * 64
        rows = [
            {"id": "app", "kind": "thread", "owner": "application", "stack_bytes": 1024},
            {"id": "worker", "kind": "workqueue", "owner": "kernel", "stack_bytes": 512},
            {"id": "irq", "kind": "interrupt", "owner": "driver", "stack_bytes": 0},
            {"id": "vendor", "kind": "vendor", "owner": "provider", "stack_bytes": 256},
            {"id": "callback", "kind": "callback", "owner": "application", "stack_bytes": 0},
        ]
        self.docs = [{"build_sha256": self.build, "phase": phase, "contexts": copy.deepcopy(rows)}
                     for phase in ("approved", "startup", "steady")]
        self.memory = {"build_sha256": self.build,
                       "context_stack_bytes": {"app": 1024, "worker": 512, "vendor": 256},
                       "kernel_stack_bytes": 256, "isr_stack_bytes": 512,
                       "total_stack_bytes": 2560}

    def run_check(self):
        return reconcile_contexts(*self.docs, self.memory, expected_build_sha256=self.build)

    def test_exact_reconciliation(self):
        before = copy.deepcopy((self.docs, self.memory))
        result = self.run_check()
        self.assertEqual(result["reconciliation"], "MATCH")
        self.assertEqual(result["approved_count"], 5)
        self.assertEqual(result["context_stack_bytes"], 1792)
        self.assertEqual(result["collector_completeness"], "NOT ASSESSED")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(before, (self.docs, self.memory))

    def test_missing_unexpected_and_mismatch(self):
        self.docs[1]["contexts"].pop(0)
        self.docs[1]["contexts"].append({"id": "unknown", "kind": "thread",
                                         "owner": "kernel", "stack_bytes": 64})
        self.docs[2]["contexts"][0]["owner"] = "other"
        self.assertEqual(self.run_check()["issues"], [
            {"phase": "startup", "id": "unknown", "reason": "UNEXPECTED"},
            {"phase": "startup", "id": "app", "reason": "MISSING"},
            {"phase": "steady", "id": "app", "reason": "ALLOCATION_MISMATCH"},
        ])

    def test_stack_reconciliation_refuses_mismatch(self):
        self.memory["context_stack_bytes"]["app"] = 1023
        self.memory["context_stack_bytes"]["extra"] = 1
        self.memory["total_stack_bytes"] += 1
        result = self.run_check()
        self.assertEqual(result["reconciliation"], "REFUSED")
        self.assertEqual([x["id"] for x in result["issues"]], ["app", "extra", "total"])

    def test_build_mismatch_and_duplicate_rejected(self):
        self.docs[2]["build_sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            self.run_check()
        self.docs[2]["build_sha256"] = self.build
        self.docs[2]["contexts"].append(copy.deepcopy(self.docs[2]["contexts"][0]))
        with self.assertRaises(ValueError):
            self.run_check()

    def pinned_inputs(self):
        from engineering.local_exchange.serialization import sha256_object
        return {name: sha256_object(value) for name, value in zip(
            ("approved", "startup", "steady", "memory"), (*self.docs, self.memory))}

    def run_pinned(self, pins):
        from engineering.platform.runtime_contexts import reconcile_pinned_contexts
        return reconcile_pinned_contexts(*self.docs, self.memory,
                                         expected_build_sha256=self.build,
                                         expected_input_sha256=pins)

    def test_pinned_reconciliation_and_record_digest(self):
        from engineering.local_exchange.serialization import sha256_object
        pins = self.pinned_inputs()
        report = self.run_pinned(pins)
        record = report["record"]
        self.assertEqual(record["input_sha256"], pins)
        self.assertEqual(record["context_reconciliation"], self.run_check())
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(report["record_sha256"], sha256_object(record))
        self.assertEqual(report, self.run_pinned(pins))
        pins["approved"] = "0" * 64
        self.assertNotEqual(record["input_sha256"], pins)

    def test_independent_input_pins_refuse_substitution(self):
        pins = self.pinned_inputs()
        for name in pins:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "input digest mismatch"):
                self.run_pinned({**pins, name: "0" * 64})
        for invalid in (None, {}, {**pins, "extra": "0" * 64}, {**pins, "approved": True}):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "input pins"):
                self.run_pinned(invalid)
        # Coherent edits can still match the old structural reconciliation;
        # they must not be accepted against the independently selected pins.
        for doc in self.docs:
            doc["contexts"][0]["owner"] = "replacement"
        self.assertEqual(self.run_check()["reconciliation"], "MATCH")
        with self.assertRaisesRegex(ValueError, "input digest mismatch"):
            self.run_pinned(pins)

    def test_pinned_mismatch_remains_refused(self):
        self.docs[2]["contexts"].pop(0)
        record = self.run_pinned(self.pinned_inputs())["record"]
        self.assertEqual(record["context_reconciliation"]["reconciliation"], "REFUSED")
        self.assertEqual(record["acceptance"], "NOT RUN")

    def cli_fixture(self, directory):
        import json
        from pathlib import Path
        args = ["--build-sha256", self.build]
        pins = self.pinned_inputs()
        for name, value in zip(("approved", "startup", "steady", "memory"), (*self.docs, self.memory)):
            path = Path(directory) / (name + ".json")
            path.write_text(json.dumps(value), encoding="utf-8")
            args += ["--" + name, str(path), "--" + name + "-sha256", pins[name]]
        return args

    def test_cli_retained_records_and_refusal_status(self):
        import io
        import json
        from contextlib import redirect_stdout, redirect_stderr
        from tempfile import TemporaryDirectory
        from engineering.platform.runtime_contexts import main
        with TemporaryDirectory() as directory:
            args = self.cli_fixture(directory)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(args), 0)
            self.assertEqual(json.loads(output.getvalue()), self.run_pinned(self.pinned_inputs()))
            self.docs[2]["contexts"].pop(0)
            args = self.cli_fixture(directory)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(args), 1)
            self.assertEqual(json.loads(output.getvalue())["record"]["context_reconciliation"]["reconciliation"],
                             "REFUSED")
            args[-1] = "0" * 64
            output = io.StringIO()
            error = io.StringIO()
            with redirect_stdout(output), redirect_stderr(error):
                self.assertEqual(main(args), 2)
            self.assertEqual(output.getvalue(), "")
            self.assertIn("input digest mismatch", error.getvalue())

    def test_cli_refuses_duplicate_and_oversized_input(self):
        import io
        from contextlib import redirect_stdout, redirect_stderr
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from engineering.platform.runtime_contexts import MAX_INPUT_BYTES, main
        with TemporaryDirectory() as directory:
            args = self.cli_fixture(directory)
            path = Path(directory) / "approved.json"
            for raw in (b'{"phase":"approved","phase":"startup"}', b" " * (MAX_INPUT_BYTES + 1)):
                path.write_bytes(raw)
                output = io.StringIO()
                error = io.StringIO()
                with redirect_stdout(output), redirect_stderr(error):
                    self.assertEqual(main(args), 2)
                self.assertEqual(output.getvalue(), "")
                self.assertIn("refused", error.getvalue())

    def test_bad_types_and_bounds(self):
        original = copy.deepcopy(self.docs)
        for value in (True, -1, 0, 1 << 63):
            self.docs[0]["contexts"][0]["stack_bytes"] = value
            with self.assertRaises(ValueError):
                self.run_check()
        self.docs = original
        self.docs[0]["contexts"] = [None] * (MAX_CONTEXTS + 1)
        with self.assertRaises(ValueError):
            self.run_check()

    def test_total_overflow_and_empty_allocation(self):
        self.memory["kernel_stack_bytes"] = (1 << 63) - 1
        self.assertEqual(self.run_check()["reconciliation"], "REFUSED")
        self.docs[0]["contexts"] = []
        with self.assertRaises(ValueError):
            self.run_check()

if __name__ == "__main__":
    unittest.main()
