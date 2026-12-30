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
import shutil
import subprocess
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


class ByteDivergenceTests(unittest.TestCase):
    """A pin must describe the committed bytes, not the bytes this host happens to hold.

    Measured 2026-12-30: run 52694552512 rejected a register whose
    `.github/workflows/verify.yml` digest had been derived from a CRLF working copy. The
    file had been staged, and `.gitattributes` sets `* text=auto eol=lf`, so the index
    held normalised LF bytes while the working copy kept the CR bytes: `git status`
    reported a clean tree, `clean_checkout()` passed, and the generator's own `--check`
    agreed with the bug on the authoring host - only a runner that checks out the
    committed blob sees different bytes, which is what a content pin is supposed to mean.
    These tests are the mechanism-level repair: the divergence is measured, published
    against, and refused by both `--check` and `--write`.
    """

    def git(self, root, *args):
        proc = subprocess.run(["git", "-c", "user.name=pin", "-c", "user.email=pin@invalid",
                               "-c", "commit.gpgsign=false", *args],
                              cwd=str(root), capture_output=True, check=False)
        self.assertEqual(proc.returncode, 0,
                         "git " + " ".join(str(arg) for arg in args) + " failed: "
                         + proc.stderr.decode("utf-8", "replace"))
        return proc.stdout

    def crlf_repo(self, tmp):
        """A real git repo whose pinned workflow is LF at HEAD and CRLF in the working copy.

        The staging step is the point. Measured in this fixture: with `.gitattributes`
        `* text=auto eol=lf`, an unstaged CRLF edit does show as ` M`, but after
        `git add` the index holds the normalised LF bytes, `git status --porcelain` is
        empty, `git ls-files --eol` reads `i/lf w/crlf`, and the working copy still holds
        the CR bytes. That is the state that poisoned the published digest: a generator
        that digests `read_bytes()` and a cleanliness test that trusts `git status` both
        agree with each other and disagree with every runner that checks out the blob.
        """
        root = Path(tmp)
        self.git(root, "init", "-q")
        (root / ".gitattributes").write_text("* text=auto eol=lf\n", encoding="utf-8",
                                             newline="\n")
        workflows = root / ".github" / "workflows"
        workflows.mkdir(parents=True)
        relative = tool.WORKFLOW_DIR / "verify.yml"
        (root / relative).write_text("name: Verify\non: [workflow_call]\njobs: {}\n",
                                     encoding="utf-8", newline="\n")
        (root / tool.REGISTER_PATH.parent).mkdir(parents=True, exist_ok=True)
        self.git(root, "add", "-A")
        self.git(root, "commit", "-q", "-m", "seed")
        # The poison: identical content, CR bytes in the working copy, then staged.
        (root / relative).write_bytes(b"name: Verify\r\non: [workflow_call]\r\njobs: {}\r\n")
        self.git(root, "add", relative.as_posix())
        return root, relative.as_posix()

    @unittest.skipUnless(shutil.which("git"), "git is required to compare a tree with HEAD")
    def test_a_staged_crlf_working_copy_is_invisible_to_git_status_but_not_to_this_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, relative = self.crlf_repo(tmp)
            self.assertEqual(self.git(root, "status", "--porcelain").strip(), b"",
                             "the fixture must reproduce the measured host condition: a "
                             "staged working copy that git reports clean")
            self.assertIn(b"w/crlf", self.git(root, "ls-files", "--eol", relative))
            self.assertIn(b"i/lf", self.git(root, "ls-files", "--eol", relative))
            findings = tool.byte_divergences(root, [relative])
            self.assertEqual(len(findings), 1, findings)
            self.assertIn("WORKTREE_BYTE_DIVERGENCE", findings[0])
            self.assertIn(relative, findings[0])
            # The committed blob is LF, so a digest of the working copy cannot equal it.
            self.assertNotIn(b"\r", self.git(root, "show", "HEAD:" + relative))

    @unittest.skipUnless(shutil.which("git"), "git is required to compare a tree with HEAD")
    def test_a_self_consistent_register_over_poisoned_bytes_is_still_refused(self):
        # The exact shape of the published defect: the register agrees with the working
        # copy it came from, so every digest matches, and it is still wrong, because the
        # bytes it pins are not the bytes any other checkout of this tree will hold.
        with tempfile.TemporaryDirectory() as tmp:
            root, relative = self.crlf_repo(tmp)
            with patch.object(tool, "derive_surface",
                              return_value=({"verify.yml"}, {"verify.yml"}, set())):
                register = tool.build_register(root)
                self.assertEqual(register["workflows"][relative],
                                 hashlib.sha256(b"name: Verify\r\non: [workflow_call]\r\n"
                                                b"jobs: {}\r\n").hexdigest(),
                                 "the fixture must digest the poisoned working-copy bytes")
                (root / tool.REGISTER_PATH).write_bytes(
                    (json.dumps(register, indent=2, sort_keys=True,
                                ensure_ascii=False) + "\n").encode("utf-8"))
                result = tool.verify(root, root / tool.REGISTER_PATH)
                self.assertEqual(len(result["findings"]), 1,
                                 "exactly one finding is expected, and it must be the byte "
                                 "guard: " + repr(result["findings"]))
                self.assertTrue(result["findings"][0].startswith("WORKTREE_BYTE_DIVERGENCE"),
                                result["findings"][0])
                self.assertEqual([f for f in result["findings"] if "IDENTITY_MISMATCH" in f], [],
                                 "the register is self-consistent; only the byte guard sees it")
                with patch.object(tool, "clean_checkout", return_value=True):
                    with self.assertRaises(ValueError) as caught:
                        tool.write_register(root)
                self.assertIn("WORKTREE_BYTE_DIVERGENCE", str(caught.exception))

    def test_the_pinned_surface_of_this_checkout_has_no_byte_divergence(self):
        # The positive control that would have caught the defect before it was published:
        # every path the register pins must digest identically in the working copy and at
        # HEAD. Vacuous on a tree with no git identity, so assert the instrument ran.
        relatives = sorted(published_register()["workflows"])
        self.assertTrue(relatives)
        probe = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"],
                               cwd=str(ROOT), capture_output=True, check=False)
        self.assertEqual(probe.stdout.strip(), b"true",
                         "this checkout has no git identity; the guard would be vacuous")
        self.assertEqual(tool.byte_divergences(ROOT, relatives), [])

    def test_pinned_workflows_are_lf_at_head_and_in_the_working_copy(self):
        # `.gitattributes` declares `* text=auto eol=lf`, so a CR byte on this surface is
        # a host-dependent digest waiting to happen. One `ls-files --eol` read covers every
        # pinned path, and the assertion is on the attribute the repository itself sets.
        relatives = sorted(published_register()["workflows"])
        proc = subprocess.run(["git", "ls-files", "--eol", "--", *relatives],
                              cwd=str(ROOT), capture_output=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        lines = [line for line in proc.stdout.decode("utf-8").splitlines() if line]
        self.assertEqual(len(lines), len(relatives),
                         "a pinned workflow is not tracked, so this control would be vacuous")
        for line in lines:
            flags, _, path = line.partition("\t")   # git pads the columns with spaces
            fields = flags.split()
            self.assertEqual(fields[0], "i/lf", "committed bytes are not LF: " + path)
            self.assertEqual(fields[1], "w/lf", "working-copy bytes are not LF: " + path)
            self.assertIn("eol=lf", " ".join(fields[2:]),
                          "the declared eol policy is not in force: " + path)


    def test_a_tree_without_git_identity_yields_no_findings_not_a_false_clean(self):
        # A fixture directory is not a repository: the guard must not invent a verdict,
        # and it must not raise either, because `--check` runs over copied trees in tests.
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(tool.byte_divergences(tmp, [".github/workflows/absent.yml"]), [])

    def test_an_absent_working_copy_is_a_divergence(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.git(Path(tmp), "init", "-q")
            findings = tool.byte_divergences(tmp, [".github/workflows/absent.yml"])
            # The path is absent from the working copy, so the refusal is named by that
            # fact first; the committed blob is unreadable here only because the fixture
            # has no commit at all.
            self.assertEqual(len(findings), 1, findings)
            self.assertIn("WORKTREE_BYTE_DIVERGENCE", findings[0])

    @unittest.skipUnless(shutil.which("git"), "git is required to compare a tree with HEAD")
    def test_a_path_with_no_committed_blob_is_refused_not_hashed(self):
        # A reached workflow that exists only in the working copy has no committed
        # identity to pin. Reading `None` as bytes would hash the absence and publish a
        # digest that matches nothing, so the refusal is named.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.git(root, "init", "-q")
            (root / ".gitattributes").write_text("* text=auto eol=lf\n", encoding="utf-8",
                                                 newline="\n")
            self.git(root, "add", ".gitattributes")
            self.git(root, "commit", "-q", "-m", "seed")
            (root / tool.WORKFLOW_DIR).mkdir(parents=True)
            untracked = root / tool.WORKFLOW_DIR / "new-leg.yml"
            untracked.write_text("name: New leg\non: [workflow_call]\njobs: {}\n",
                                 encoding="utf-8", newline="\n")
            relative = (tool.WORKFLOW_DIR / "new-leg.yml").as_posix()
            findings = tool.byte_divergences(root, [relative])
            self.assertEqual(len(findings), 1, findings)
            self.assertIn("WORKTREE_BYTE_DIVERGENCE", findings[0])
            self.assertIn("no committed blob at HEAD", findings[0])

    BARE_CALLS = ("subprocess.run(", "subprocess.check_output(", "subprocess.check_call(",
                  "subprocess.call(")

    @classmethod
    def unbounded_processes(cls, source):
        """Every bare process start in `source`, ignoring the line that only names one.

        The same keyword test `tests/test_tooling_layout.py::BoundedProcessTests` applies to
        `src/engineering` with an AST walk; this is its textual twin over one file, kept local so
        a reviewer can run it without the whole ledger.
        """
        return [marker for line in source.splitlines() if not line.lstrip().startswith("#")
                for marker in cls.BARE_CALLS if marker in line]

    def test_an_unanswered_git_probe_is_a_refusal_neither_verdict(self):
        # `PRD-333` requires every external process a gate starts to be bounded, and the bound
        # only helps if the timeout is read as "unknown". Mapping it to `[]` would report a
        # clean tree; mapping it to a missing blob would invent a divergence. Measured before
        # this test: both sites called bare `subprocess.run`, so a hung `git` held the step open
        # until the job wall cancelled it and the leg lost its verdict entirely.
        stalled = subprocess.TimeoutExpired(cmd=["git", "rev-parse"], timeout=120)
        with tempfile.TemporaryDirectory() as tmp:
            self.git(Path(tmp), "init", "-q")
            with patch.object(tool, "run_bounded", side_effect=stalled):
                with self.assertRaises(tool.SurfacePinRefusal) as caught:
                    tool.byte_divergences(tmp, [".github/workflows/verify.yml"])
                self.assertIn("unmeasured, not absent", str(caught.exception))
                with self.assertRaises(tool.SurfacePinRefusal) as blob:
                    tool.committed_blob(tmp, ".github/workflows/verify.yml")
                self.assertIn("unknown, not clean", str(blob.exception))

    def test_the_module_starts_no_process_without_a_bound(self):
        """The bound is pinned structurally, because a re-added bare call is the regression."""
        source = (ROOT / "src" / "engineering" / "tooling" / "verification"
                  / "automation_surface_pins.py").read_text(encoding="utf-8")
        self.assertEqual(self.unbounded_processes(source), [],
                         "an unguarded process start returned: "
                         + "; ".join(self.unbounded_processes(source)))
        self.assertEqual(source.count("run_bounded(["), 2,
                         "both git probes must go through the shared bounded helper")

    def test_the_detector_fires_on_the_pre_fix_form(self):
        # Without this the empty list above could be an inert string match. Both samples are the
        # shapes this module carried before the bound landed, quoted from the merged tree.
        for sample in ('        proc = subprocess.run(["git", "cat-file", "blob", "HEAD:x"],\n'
                       '                              cwd=str(root), capture_output=True)',
                       '        git = lambda *a: subprocess.check_output(["git", *a], cwd=root)'):
            self.assertEqual(len(self.unbounded_processes(sample)), 1, sample)
        self.assertEqual(self.unbounded_processes("        # bare subprocess.run() is refused\n"
                                                 "        run_bounded([\"git\", \"status\"])"), [],
                         "a comment naming the form must not count as a call site")

    def test_the_writer_refuses_a_byte_divergent_tree(self):
        with patch.object(tool, "clean_checkout", return_value=True), patch.object(
                tool, "byte_divergences",
                return_value=["WORKTREE_BYTE_DIVERGENCE .github/workflows/x.yml: n/a"]):
            with self.assertRaises(ValueError) as caught:
                tool.write_register(ROOT)
        self.assertIn("committed bytes", str(caught.exception))
        self.assertIn("WORKTREE_BYTE_DIVERGENCE", str(caught.exception))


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
