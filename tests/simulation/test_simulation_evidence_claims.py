# SPDX-License-Identifier: Apache-2.0
"""Negative fixtures for the simulation evidence-claim gate.

These tests never run an emulator. They prove that the gate rejects a completion
claim that has no retained artifact and no run binding, a binding to a revision that
does not exist, and a malformed run reference, and that it accepts the two explicit
forms the remediation permits.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.tooling.simulation import simulation_evidence_claims as gate

REVISION = ""  # filled by make_repo
WORKFLOW = ".github/workflows/verify-renode.yml"
MARKER = gate.MARKER.format(binding_id="run-1")
STATUS = "RETAINED EXTERNALLY - NOT REPRODUCIBLE IN-TREE"


def have_git():
    return shutil.which("git") is not None


def make_repo(root):
    """A git repo with one commit, so revision resolution is exercised for real."""
    def run(*args):
        subprocess.run(("git", *args), cwd=str(root), check=True, capture_output=True)
    run("init", "-q")
    (root / ".gitignore").write_text("", encoding="utf-8")
    run("config", "user.email", "gate@example.invalid")
    run("config", "user.name", "Gate Fixture")
    return run


def write_tree(run, root, document, body, register, artifacts=None):
    (root / ".github/workflows").mkdir(parents=True, exist_ok=True)
    (root / WORKFLOW).write_text("name: fixture\n", encoding="utf-8")
    path = root / document
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8", newline="\n")
    (root / gate.REGISTER).parent.mkdir(parents=True, exist_ok=True)
    (root / gate.REGISTER).write_text(json.dumps(register, indent=2, ensure_ascii=False) + "\n",
                                      encoding="utf-8", newline="\n")
    for name, blob in (artifacts or {}).items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
    run("add", "-A")
    run("commit", "-q", "-m", "fixture")
    return subprocess.check_output(("git", "rev-parse", "HEAD"), cwd=str(root), text=True).strip()


def strip_lines(register):
    """The register as authored, ignoring the derived line numbers."""
    return {**register, "claims": [{k: v for k, v in entry.items() if k != "line"}
                                   for entry in register.get("claims", [])]}


def register_for(binding, claim, scope="docs/**/*.md"):
    return {"schema": gate.SCHEMA, "status": "ACTIVE", "scope": [scope],
            "bindings": [binding], "claims": [claim]}


def external_binding(revision, run_id="12345678901"):
    return {"id": "run-1", "workflow": WORKFLOW, "run_id": run_id, "revision": revision,
            "url": "https://example.invalid/actions/runs/" + run_id,
            "retention": "external", "reproducible_in_tree": False, "artifact_digests": [],
            "status": STATUS, "notes": "fixture"}


def completion_claim(document="docs/lab.md"):
    return {"id": "C-001", "document": document, "line": 1,
            "anchor": "Renode campaign passed on the pinned target.",
            "classification": "completion_claim", "resolution": "external_ci_run",
            "binding": "run-1", "assertion": "fixture", "run_references": []}


DOC_WITH_BINDING = ("# Lab\n\nRenode campaign passed on the pinned target.\n\n"
                    + MARKER + "\n\nEvidence status: " + STATUS + ".\n")
DOC_WITHOUT_BINDING = "# Lab\n\nRenode campaign passed on the pinned target.\n"


class GateFixtureTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.run = make_repo(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def build(self, document, body, binding, claim, artifacts=None):
        revision = write_tree(self.run, self.root, document, body,
                              register_for(binding, claim), artifacts)
        binding["revision"] = revision
        claim["line"] = 3
        (self.root / document).write_text(body, encoding="utf-8", newline="\n")
        (self.root / gate.REGISTER).write_text(
            json.dumps(register_for(binding, claim), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8", newline="\n")
        self.run("add", "-A")
        self.run("commit", "-q", "-m", "bind revision")
        return revision

    def test_bound_external_claim_passes(self):
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        report = gate.check(self.root)
        self.assertTrue(report["valid"], report["errors"])
        self.assertEqual(report["summary"]["claims_detected"], 1)
        self.assertEqual(report["summary"]["external_bindings"], 1)
        self.assertEqual(report["summary"]["in_tree_bindings"], 0)

    def test_completion_claim_without_any_binding_fails(self):
        # The prose asserts a campaign passed but carries no machine-readable binding.
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITHOUT_BINDING, binding, completion_claim())
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("not marked with binding id" in e for e in report["errors"]),
                        report["errors"])

    def test_completion_claim_with_resolution_none_fails(self):
        binding = external_binding("")
        claim = completion_claim()
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, claim)
        claim = dict(claim, resolution="none", classification="completion_claim")
        (self.root / gate.REGISTER).write_text(
            json.dumps(register_for(binding, claim), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("names no binding" in e or "has resolution 'none'" in e
                            for e in report["errors"]), report["errors"])

    def test_missing_binding_marker_in_document_fails(self):
        # The register claims a binding that the prose never declares.
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITHOUT_BINDING, binding, completion_claim())
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("not marked with binding id" in e for e in report["errors"]),
                        report["errors"])

    def test_unregistered_completion_claim_fails(self):
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITHOUT_BINDING, binding, completion_claim())
        (self.root / gate.REGISTER).write_text(
            json.dumps(register_for(binding, {"id": "C-009", "document": "docs/other.md",
                                              "line": 1, "anchor": "nothing",
                                              "classification": "not_a_completion_claim",
                                              "resolution": "none",
                                              "reason": "placeholder entry for the fixture"}),
                     indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("unregistered claim [completion_claim]" in e for e in report["errors"]),
                        report["errors"])

    def test_binding_to_nonexistent_revision_fails(self):
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        binding["revision"] = "0" * 40
        (self.root / gate.REGISTER).write_text(
            json.dumps(register_for(binding, completion_claim()), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("does not resolve to a commit" in e for e in report["errors"]),
                        report["errors"])

    def test_binding_run_id_not_named_by_its_url_fails(self):
        # A binding whose url and run reference disagree cannot be checked by a reader.
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        binding["run_id"] = "99999999999"
        (self.root / gate.REGISTER).write_text(
            json.dumps(register_for(binding, completion_claim()), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("url does not name run" in e for e in report["errors"]),
                        report["errors"])

    def test_binding_without_a_url_fails(self):
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        del binding["url"]
        (self.root / gate.REGISTER).write_text(
            json.dumps(register_for(binding, completion_claim()), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("records no url" in e for e in report["errors"]), report["errors"])

    def test_binding_to_a_revision_outside_the_checkout_lineage_fails(self):
        # The commit exists in the object store but is not an ancestor of HEAD, so it
        # describes no run of this repository revision.
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        side = subprocess.check_output(
            ("git", "rev-parse", "HEAD"), cwd=str(self.root), text=True).strip()
        (self.root / "side.txt").write_text("side\n", encoding="utf-8")
        self.run("checkout", "-q", "--orphan", "side")
        self.run("add", "-A")
        self.run("commit", "-q", "-m", "side branch")
        orphan = subprocess.check_output(
            ("git", "rev-parse", "HEAD"), cwd=str(self.root), text=True).strip()
        self.run("checkout", "-q", side)
        self.assertNotEqual(orphan, side)
        binding["revision"] = orphan
        (self.root / gate.REGISTER).write_text(
            json.dumps(register_for(binding, completion_claim()), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("outside the lineage" in e for e in report["errors"]),
                        report["errors"])

    def test_malformed_run_reference_fails(self):
        binding = external_binding("", run_id="12345678901x")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        binding["run_id"] = "run-unknown"
        (self.root / gate.REGISTER).write_text(
            json.dumps(register_for(binding, completion_claim()), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("malformed run reference" in e for e in report["errors"]),
                        report["errors"])

    def test_malformed_run_number_in_prose_is_still_a_claim(self):
        # A bare "run 4825743197" with no register entry is not silently acceptable.
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        (self.root / "docs/lab.md").write_text(
            DOC_WITH_BINDING + "\nNative CI 12345678 reported a green campaign.\n",
            encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("unregistered claim" in e for e in report["errors"]), report["errors"])

    def test_in_tree_binding_requires_real_tracked_digest(self):
        binding = {"id": "run-1", "workflow": WORKFLOW, "run_id": "12345678901",
                   "revision": "", "retention": "in_tree",
                   "artifact_digests": [{"path": "simulation/build/renode-results.tsv",
                                         "sha256": "a" * 64}],
                   "status": "RETAINED IN-TREE"}
        claim = dict(completion_claim(), resolution="retained_in_tree")
        body = ("# Lab\n\nRenode campaign passed on the pinned target; "
                "digest=sha256:artifact.\n\n" + MARKER + "\n")
        self.build("docs/lab.md", body, binding, claim,
                   artifacts={"simulation/build/renode-results.tsv": b"not an emulator run\n"})
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("digest mismatch" in e for e in report["errors"]), report["errors"])

    def test_qualified_narration_needs_its_qualifier(self):
        binding = external_binding("")
        claim = {"id": "C-001", "document": "docs/lab.md", "line": 3,
                 "anchor": "33 Renode host tests passed with no retained artifact in-tree.",
                 "classification": "qualified_assertion", "resolution": "unretained_narration",
                 "assertion": "fixture", "qualifier": gate.QUALIFIER, "run_references": []}
        body = "# Lab\n\n33 Renode host tests passed with no retained artifact in-tree.\n"
        self.build("docs/lab.md", body, binding, claim)
        report = gate.check(self.root)
        self.assertTrue(report["valid"], report["errors"])
        # Mutation: strip the qualifier. The narration now reads as an evidenced completion.
        (self.root / "docs/lab.md").write_text(
            "# Lab\n\n33 Renode host tests passed on the pinned target.\n", encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("completion_claim" in e for e in report["errors"]), report["errors"])
        self.assertTrue(any("unregistered claim" in e or "current wording is 'completion_claim'" in e
                            for e in report["errors"]), report["errors"])

    def test_stale_register_entry_fails(self):
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        (self.root / "docs/lab.md").write_text("# Lab\n\nNothing asserted here.\n",
                                               encoding="utf-8", newline="\n")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("stale register entry" in e for e in report["errors"]), report["errors"])

    def test_shipped_register_needs_no_relocation_and_stays_byte_clean(self):
        # Proves the committed register is line-consistent without touching it: the
        # refresh runs against a copy, so a drifted register fails the test rather than
        # quietly repairing the working tree during a test run.
        root = gate.ROOT
        with TemporaryDirectory() as tmp:
            probe = Path(tmp) / "evidence-claims.json"
            original = (root / gate.REGISTER).read_bytes()
            probe.write_bytes(original)
            refresh = gate.refresh_lines(root, probe)
            self.assertEqual(refresh["relocated"], [],
                             "register lines drifted; run: " + gate.REFRESH_COMMAND)
            self.assertEqual(refresh["unmatched"], [],
                             "a register anchor no longer matches exactly one detected claim")
            self.assertFalse(refresh["changed"])
            self.assertEqual(probe.read_bytes(), original)

    def test_refresh_relocates_a_moved_anchor_and_changes_no_other_field(self):
        binding = external_binding("")
        claim = completion_claim()
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, claim)
        self.assertTrue(gate.check(self.root)["valid"], gate.check(self.root)["errors"])
        # Two prose lines above the claim move it; the claim itself is untouched.
        shifted = DOC_WITH_BINDING.replace(
            "\nRenode campaign passed",
            "\nContext added above the claim.\nMore context.\n\nRenode campaign passed", 1)
        (self.root / "docs/lab.md").write_text(shifted, encoding="utf-8", newline="\n")
        drifted = gate.check(self.root)
        self.assertFalse(drifted["valid"])
        self.assertEqual(drifted["line_drifts"], 1)
        self.assertTrue(any(gate.DRIFT_TOKEN in e for e in drifted["errors"]), drifted["errors"])

        before = json.loads((self.root / gate.REGISTER).read_text(encoding="utf-8"))
        refresh = gate.refresh_lines(self.root)
        self.assertEqual(refresh["relocated"], ["C-001: 3 -> 6"], refresh)
        self.assertEqual(refresh["unmatched"], [])
        self.assertTrue(refresh["changed"])
        after = json.loads((self.root / gate.REGISTER).read_text(encoding="utf-8"))
        self.assertEqual(strip_lines(before), strip_lines(after),
                         "a refresh may only relocate lines, never reword, reclassify or rebind a claim")
        self.assertEqual(after["claims"][0]["line"], 6)
        self.assertEqual(
            shifted.splitlines().index("Renode campaign passed on the pinned target.") + 1, 6,
            "the refreshed line must be where the anchor actually sits")
        self.assertNotIn(b"\r\n", (self.root / gate.REGISTER).read_bytes(),
                         "the controlled register stays LF-only through a refresh")
        self.assertTrue(gate.check(self.root)["valid"], gate.check(self.root)["errors"])
        # And it converges: a second refresh has nothing left to move.
        again = gate.refresh_lines(self.root)
        self.assertEqual(again["relocated"], [])
        self.assertFalse(again["changed"])

    def test_refresh_refuses_an_anchor_it_cannot_match_exactly_once(self):
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        (self.root / "docs/lab.md").write_text("# Lab\n\nNothing asserted here.\n",
                                               encoding="utf-8", newline="\n")
        before = (self.root / gate.REGISTER).read_bytes()
        refresh = gate.refresh_lines(self.root)
        self.assertEqual(refresh["relocated"], [])
        self.assertEqual(refresh["unmatched"], ["C-001"])
        self.assertFalse(refresh["changed"])
        self.assertEqual((self.root / gate.REGISTER).read_bytes(), before,
                         "a refused entry must not be rewritten, not even its line")
        report = gate.check(self.root)
        self.assertFalse(report["valid"])
        self.assertTrue(any("stale register entry" in e for e in report["errors"]), report["errors"])

    def test_refresh_cannot_launder_a_claim_whose_wording_changed(self):
        # A prose edit can move a claim AND change what it asserts. Relocating the line
        # must never rewrite the classification to agree with the new wording, or the
        # derivation check becomes escapable.
        binding = external_binding("")
        self.build("docs/lab.md", DOC_WITH_BINDING, binding, completion_claim())
        reworded = DOC_WITH_BINDING.replace(
            "# Lab\n\nRenode campaign passed",
            "# Lab\n\n# Acceptance criteria\n\nRenode campaign passed", 1)
        (self.root / "docs/lab.md").write_text(reworded, encoding="utf-8", newline="\n")
        drifted = gate.check(self.root)
        self.assertFalse(drifted["valid"])
        self.assertEqual(drifted["line_drifts"], 1)
        self.assertTrue(any("current wording is 'not_a_completion_claim'" in e
                            for e in drifted["errors"]), drifted["errors"])

        refresh = gate.refresh_lines(self.root)
        self.assertEqual(refresh["relocated"], ["C-001: 3 -> 5"], refresh)
        after = json.loads((self.root / gate.REGISTER).read_text(encoding="utf-8"))
        self.assertEqual(after["claims"][0]["classification"], "completion_claim",
                         "a refresh may move a line but may not re-decide what the claim asserts")
        self.assertEqual(after["claims"][0]["resolution"], "external_ci_run")
        rechecked = gate.check(self.root)
        self.assertEqual(rechecked["line_drifts"], 0)
        self.assertFalse(rechecked["valid"],
                         "the reworded claim must still fail the gate after a refresh")
        self.assertTrue(any("current wording is 'not_a_completion_claim'" in e
                            for e in rechecked["errors"]), rechecked["errors"])

    def test_prescriptive_checklist_wording_is_not_a_completion_claim(self):
        self.assertEqual(
            gate.derive_classification("- [ ] The exact-main CI campaign passes with retained evidence"),
            "not_a_completion_claim")

    def test_run_reference_narration_still_needs_an_entry(self):
        self.assertEqual(
            gate.derive_classification("Native CI 47449360810 failed compiling the client", False),
            "not_a_completion_claim")
        self.assertEqual(
            gate.derive_classification("Native CI 47449360810 passed the four-node campaign", False),
            "completion_claim")


@unittest.skipUnless(have_git(), "git is required to resolve bound revisions")
class LiveRepositoryTests(unittest.TestCase):
    """The shipped register must describe the shipped documentation exactly."""

    ROOT = gate.ROOT

    def test_repository_register_passes(self):
        report = gate.check(self.ROOT)
        self.assertTrue(report["valid"], "\n".join(report["errors"]))
        self.assertGreaterEqual(report["summary"]["register_entries"], 40)
        self.assertEqual(report["summary"]["in_tree_bindings"], 0,
                         "no emulator artifact is retained in-tree; do not claim otherwise")

    def test_no_simulated_artifact_is_recorded_as_retained(self):
        register = json.loads((self.ROOT / gate.REGISTER).read_text(encoding="utf-8"))
        for binding in register["bindings"]:
            if binding["retention"] != "external":
                continue
            self.assertIs(binding["reproducible_in_tree"], False)
            self.assertIn("NOT REPRODUCIBLE IN-TREE", binding["status"])
            self.assertEqual(binding["artifact_digests"], [])

    def test_completion_claims_are_all_bound(self):
        register = json.loads((self.ROOT / gate.REGISTER).read_text(encoding="utf-8"))
        bound = {b["id"] for b in register["bindings"]}
        for claim in register["claims"]:
            if claim["classification"] == "completion_claim":
                self.assertIn(claim["resolution"], {"retained_in_tree", "external_ci_run"})
                self.assertIn(claim["binding"], bound)

    def test_linux_blocker_is_recorded_as_unresolved(self):
        register = json.loads((self.ROOT / gate.REGISTER).read_text(encoding="utf-8"))
        text = " ".join(register["unresolved_blockers"])
        self.assertIn("ZARC-REV-000006", text)
        self.assertIn("Windows", text)
        doc = (self.ROOT / "docs/verification/emulator-evidence-scope.md").read_text(encoding="utf-8")
        self.assertIn("NOT", doc)


if __name__ == "__main__":
    unittest.main()
