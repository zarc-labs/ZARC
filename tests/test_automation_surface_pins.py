# SPDX-License-Identifier: Apache-2.0
"""The automation-surface register must pin every reached workflow - and say it is not review.

Finding Z-08 (`docs/governance/expert-review-remediation-2026-12-19.md` section 3)
measured that most workflow files reached by the consolidated verification carry no
digest pin anywhere. The owner authorised option (b): a distinct content-integrity
register that states "pinned, not reviewed", gated so any edit to a reached workflow
without a register refresh fails.

The negative controls here are the point of the file, not an accessory: a pin gate that
cannot reject a forged digest, a stale digest, a dropped entry, an unreached entry or a
relabelling of its own semantics would be decoration. Each control mutates a copy of
the published register in a temp directory and asserts the gate exits non-zero while
naming the finding; the digests and the derivation are always recomputed from this
checkout, so the copy can never be trusted.
"""
from __future__ import annotations

from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.tooling.verification import automation_surface_pins as tool
from engineering.tooling.verification.aggregate_verification import (
    CONSOLIDATED_FILE,
    GATE_WORKFLOWS,
    NESTED_GATE_WORKFLOWS,
    consolidated_call_jobs,
)

ROOT = Path(__file__).resolve().parents[1]


def published_register():
    return json.loads((ROOT / tool.REGISTER_PATH).read_text(encoding="utf-8"))


class SurfaceDerivationTests(unittest.TestCase):
    """The surface is computed from the consolidated graph, never carried as a list."""

    def test_the_derived_surface_is_the_transitive_closure_of_the_consolidated_calls(self):
        direct, reached, nested = tool.derive_surface(ROOT)
        self.assertEqual(direct, set(consolidated_call_jobs(ROOT).values()),
                         "the direct legs must be exactly the consolidated call inventory")
        self.assertTrue(direct <= reached)
        self.assertEqual(nested, reached - direct)
        # Every mandatory gate of the recorded inventory is reached, hence pinned.
        self.assertTrue(set(GATE_WORKFLOWS.values()) <= reached,
                        "a recorded gate is not on the pinned automation surface")
        # The nested gates the inventory records are reached through their parents.
        for name in NESTED_GATE_WORKFLOWS.values():
            self.assertIn(name, reached)
        on_disk = {path.name for path in (ROOT / ".github/workflows").glob("*.yml")}
        self.assertTrue(reached <= on_disk, "the derivation names a workflow that does not exist")

    def test_a_refused_call_shape_is_a_refusal_not_a_smaller_surface(self):
        # `_calls` rejects a job with more than one `uses:` leg or a conditional call.
        # The derivation must raise there: a surface that silently dropped an
        # unparseable leg would pin less than it claims to pin.
        with tempfile.TemporaryDirectory() as tmp:
            workflows = Path(tmp) / ".github" / "workflows"
            workflows.mkdir(parents=True)
            (workflows / CONSOLIDATED_FILE).write_text(
                "name: Consolidated main verification\n"
                "on: [workflow_call]\n"
                "jobs:\n"
                "  two-calls:\n"
                "    uses: ./.github/workflows/a.yml\n"
                "    uses: ./.github/workflows/b.yml\n",
                encoding="utf-8", newline="\n")
            with self.assertRaises(ValueError):
                tool.derive_surface(tmp)


class RegisterSemanticsTests(unittest.TestCase):
    """The register states what a digest proves, and describes this checkout exactly."""

    def setUp(self):
        self.register = published_register()

    def test_the_register_states_pinned_not_reviewed(self):
        self.assertEqual(self.register["meaning"], tool.MEANING)
        self.assertIn("pinned, not reviewed", tool.MEANING)
        self.assertIn("no review is claimed or implied", tool.MEANING)
        self.assertIn("review", tool.NOT_EVIDENCE_OF)
        self.assertEqual(self.register["not_evidence_of"], tool.NOT_EVIDENCE_OF)
        self.assertEqual(self.register["acceptance"], "NOT RUN")
        self.assertEqual(self.register["pin_algorithm"], "sha256-file-bytes")

    def test_the_derivation_block_is_recomputed_not_carried(self):
        direct, reached, nested = tool.derive_surface(ROOT)
        derivation = self.register["derivation"]
        self.assertEqual(derivation["consolidated_workflow"], CONSOLIDATED_FILE)
        self.assertEqual(derivation["direct_calls"], len(direct))
        self.assertEqual(derivation["reached_workflows"], len(reached))
        self.assertEqual(derivation["nested_workflows"],
                         sorted((tool.WORKFLOW_DIR / name).as_posix() for name in nested))

    def test_the_published_register_describes_this_checkout(self):
        result = tool.verify(ROOT, ROOT / tool.REGISTER_PATH)
        self.assertEqual(result["findings"], [])

    def test_the_check_gate_passes_on_the_truthful_register(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = tool.main(["--check"])
        self.assertEqual(code, 0)
        self.assertIn("PASS", buffer.getvalue())
        self.assertIn("pinned, not reviewed", buffer.getvalue())


class NegativeControlTests(unittest.TestCase):
    """A checker that cannot fail is worthless: every refusal must fire."""

    def run_check_on(self, mutate):
        """Tamper with a temp copy of the register; return (exit code, stdout)."""
        document = published_register()
        mutate(document)
        with tempfile.TemporaryDirectory() as tmp:
            forged = Path(tmp) / "register.json"
            forged.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n",
                              encoding="utf-8", newline="\n")
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = tool.main(["--check", "--register", str(forged)])
        return code, buffer.getvalue()

    def test_a_forged_digest_is_rejected(self):
        target = sorted(published_register()["workflows"])[0]

        def mutate(document):
            document["workflows"][target] = "f" * 64

        code, output = self.run_check_on(mutate)
        self.assertNotEqual(code, 0)
        self.assertIn("IDENTITY_MISMATCH", output)
        self.assertIn(target, output)

    def test_a_stale_digest_of_other_bytes_is_rejected(self):
        # A digest that is well-formed hex but hashes different content: exactly what
        # a register left unrefreshed after a workflow edit looks like.
        target = sorted(published_register()["workflows"])[0]

        def mutate(document):
            document["workflows"][target] = hashlib.sha256(b"stale bytes").hexdigest()

        code, output = self.run_check_on(mutate)
        self.assertNotEqual(code, 0)
        self.assertIn("IDENTITY_MISMATCH", output)

    def test_a_dropped_entry_is_rejected(self):
        target = sorted(published_register()["workflows"])[0]

        def mutate(document):
            del document["workflows"][target]

        code, output = self.run_check_on(mutate)
        self.assertNotEqual(code, 0)
        self.assertIn("SURFACE_PATH_UNPINNED", output)
        self.assertIn(target, output)

    def test_an_unreached_entry_is_rejected(self):
        def mutate(document):
            document["workflows"][".github/workflows/not-reached.yml"] = "0" * 64

        code, output = self.run_check_on(mutate)
        self.assertNotEqual(code, 0)
        self.assertIn("REGISTER_PATH_NOT_REACHED", output)

    def test_a_malformed_digest_is_rejected(self):
        target = sorted(published_register()["workflows"])[0]

        def mutate(document):
            document["workflows"][target] = "not-a-digest"

        code, output = self.run_check_on(mutate)
        self.assertNotEqual(code, 0)
        self.assertIn("MALFORMED_DIGEST", output)

    def test_a_relabelled_meaning_is_rejected(self):
        # The register may never be laundered into a review-coverage claim: removing
        # the "pinned, not reviewed" semantics is itself a finding.
        def mutate(document):
            document["meaning"] = ("These workflow files were reviewed and accepted; the "
                                   "register is evidence of review coverage.")

        code, output = self.run_check_on(mutate)
        self.assertNotEqual(code, 0)
        self.assertIn("pinned, not reviewed", output)

    def test_a_softened_not_evidence_of_list_is_rejected(self):
        def mutate(document):
            document["not_evidence_of"] = [item for item in document["not_evidence_of"]
                                           if item != "review"]

        code, output = self.run_check_on(mutate)
        self.assertNotEqual(code, 0)
        self.assertIn("not_evidence_of", output)

    def test_a_carried_forward_derivation_is_rejected(self):
        def mutate(document):
            document["derivation"]["direct_calls"] += 1

        code, output = self.run_check_on(mutate)
        self.assertNotEqual(code, 0)
        self.assertIn("derivation differs", output)

    def test_a_missing_register_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = tool.main(["--check", "--register", str(Path(tmp) / "absent.json")])
        self.assertNotEqual(code, 0)
        self.assertIn("REGISTER_UNREADABLE", buffer.getvalue())


class WriterTests(unittest.TestCase):
    """The writer publishes from a clean checkout only, and deterministically."""

    def test_write_refuses_a_dirty_tree(self):
        with patch.object(tool, "clean_checkout", return_value=False):
            with self.assertRaises(ValueError):
                tool.write_register(ROOT)

    def test_the_serialisation_is_deterministic_and_lf_only(self):
        first = (json.dumps(tool.build_register(ROOT), indent=2, sort_keys=True,
                            ensure_ascii=False) + "\n").encode("utf-8")
        second = (json.dumps(tool.build_register(ROOT), indent=2, sort_keys=True,
                             ensure_ascii=False) + "\n").encode("utf-8")
        self.assertEqual(first, second)
        self.assertNotIn(b"\r\n", first)


if __name__ == "__main__":
    unittest.main()
