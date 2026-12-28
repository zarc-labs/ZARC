# SPDX-License-Identifier: Apache-2.0
"""Negative fixtures for the in-tree CI-artifact digest manifest (ZARC-REV-000003).

The producer is only useful if its refusal is provable. Every test here asks for a
binding the tree does not support and asserts the gate says no: a row that names no
bytes, a digest that drifted, an untracked artifact, a verdict the author typed
instead of reading, a summary edited to disagree with its rows, a revision outside
the lineage of the checkout, a run url pointing at a different run, an obligation
outside the controlled register, and a second binding for one obligation.

The later tests are the positive controls. They prove the gate is not a tautology
that always fails: a binding whose bytes really are in the tree, whose verdict
really is carried by the artifact, and whose revision really resolves, is accepted
-- and the committed repository manifest is accepted with zero bindings, which is
the honest state at this revision.
"""
import copy
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
from contextlib import redirect_stdout
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.tooling.evidence import ci_artifact_manifest as gate
from engineering.tooling.evidence import master_rtm

REQUIREMENTS_CSV = Path("docs/requirements/requirements.csv")
CLAUSES_CSV = Path("docs/requirements/clauses.csv")
WORKFLOW = ".github/workflows/verify-fixture.yml"
ARTIFACT = Path("artifacts/run-1/result.json")
OBLIGATION = "ZARC-VER-001"


def have_git():
    return shutil.which("git") is not None


def register_rows():
    """The two smallest registers that still carry the obligation columns the gate reads."""
    return {
        REQUIREMENTS_CSV: "ID,Requirement,Status\n" + "".join(
            f"ZARC-VER-{index:03d},fixture requirement {index},DRAFT\n"
            for index in range(1, 21)),
        CLAUSES_CSV: "Clause_ID,Parent_ID,Clause\n"
                     "ZARC-VER-001-C-01,ZARC-VER-001,fixture clause\n",
    }


def make_repo(root):
    """A real git repository, so tracking, blob identity and lineage are exercised for real."""
    def run(*args):
        subprocess.run(("git", *args), cwd=str(root), check=True, capture_output=True)
    run("init", "-q")
    run("config", "user.email", "manifest@example.invalid")
    run("config", "user.name", "Manifest Fixture")
    for relative, body in register_rows().items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8", newline="\n")
    (root / WORKFLOW).parent.mkdir(parents=True, exist_ok=True)
    (root / WORKFLOW).write_text("name: fixture\n", encoding="utf-8", newline="\n")
    artifact = root / ARTIFACT
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(json.dumps({"verdict": "PASS", "case": "SAFE-OFFSET-EDGE"}) + "\n",
                        encoding="utf-8", newline="\n")
    run("add", "-A")
    run("commit", "-q", "-m", "fixture")
    return run


def revision(root):
    return subprocess.check_output(("git", "rev-parse", "HEAD"), cwd=str(root),
                                   text=True).strip()


def digest(root, relative):
    return hashlib.sha256((root / relative).read_bytes()).hexdigest()


def blob(root, relative):
    return subprocess.check_output(("git", "rev-parse", "HEAD:" + Path(relative).as_posix()),
                                   cwd=str(root), text=True).strip()


def binding(root, obligation=OBLIGATION, verdict="PASS", **overrides):
    """A binding that is true of the fixture tree, with optional per-field sabotage."""
    row = {
        "binding_id": "run-1-" + obligation,
        "obligation_id": obligation,
        "verdict": verdict,
        "verdict_field": "verdict",
        "executed_at": "2026-12-28T09:00:00Z",
        "execution_environment": "ubuntu-latest / cpython-3.12",
        "artifact": {"path": ARTIFACT.as_posix(), "sha256": digest(root, ARTIFACT),
                     "bytes": (root / ARTIFACT).stat().st_size, "git_blob": blob(root, ARTIFACT)},
        "produced_by": {"workflow": WORKFLOW, "run_id": "123456",
                        "url": "https://github.com/zarc-labs/zarc/actions/runs/123456",
                        "revision": revision(root)},
    }
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(row.get(key), dict):
            row[key] = {**row[key], **value}
        else:
            row[key] = value
    return row


def document(root, bindings=None, recorded_at="2026-12-28T09:00:00Z"):
    rows = [] if bindings is None else bindings
    doc = gate.empty_document(root, recorded_at)
    doc["bindings"] = rows
    doc["counts"] = gate.derive_counts(rows, root)
    doc["status"] = "BINDINGS_ATTESTED" if rows else "NO_BINDING_ATTESTED"
    return doc


def quiet(argv):
    """The command-line surface prints its verdict; a test asserts the code and the verdict."""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = gate.main(argv)
    return code, buffer.getvalue()


@unittest.skipUnless(have_git(), "git is required to prove an in-tree binding")
class CommittedManifestTests(unittest.TestCase):
    """What the repository actually ships must satisfy the gate on its own terms."""

    @classmethod
    def setUpClass(cls):
        cls.path = gate.ROOT / gate.MANIFEST_REL
        cls.document = json.loads(cls.path.read_text(encoding="utf-8"))

    def test_the_committed_manifest_holds_and_is_empty(self):
        self.assertTrue(self.path.is_file(), "the manifest is a controlled artifact, not a "
                                           "runtime convenience; it must exist in the tree")
        problems, bindings = gate.verify(self.document, gate.ROOT)
        self.assertEqual([], problems, "\n".join(problems))
        self.assertEqual([], bindings, "the committed manifest must attest no binding until a "
                                     "hosted run retains one")

    def test_the_committed_manifest_declares_the_authority_it_answers(self):
        self.assertEqual("ZARC-REV-000003", self.document["authority"]["finding"])
        self.assertFalse(self.document["authority"]["closed_by_this_record"],
                         "publishing a producer does not close the finding it names")
        register = json.loads((gate.ROOT / "simulation/evidence-claims.json")
                              .read_text(encoding="utf-8"))
        self.assertIn(self.document["authority"]["quoted_acceptance"],
                      json.dumps(register["unresolved_blockers"]),
                      "the quoted acceptance must be the register's own words, not a paraphrase")

    def test_check_and_show_are_quiet_on_the_shipped_state(self):
        for argv in (["--check"], ["--show"]):
            with self.subTest(argv=argv):
                code, output = quiet(argv)
                self.assertEqual(0, code, output)

    def test_no_command_line_route_writes_bindings_that_are_not_recorded(self):
        code, output = quiet(["--show"])
        self.assertEqual(0, code, output)
        shown = json.loads(output)
        self.assertEqual(0, shown["bindings"])
        self.assertEqual(0, shown["executed_verdicts"])
        self.assertEqual("NO_BINDING_ATTESTED", shown["status"])

    def test_the_master_rtm_reads_no_binding_from_the_shipped_state(self):
        self.assertEqual({}, gate.verified_bindings(gate.ROOT))


@unittest.skipUnless(have_git(), "git is required to prove an in-tree binding")
class RefusalTests(unittest.TestCase):
    """Every admissible-looking forgery must be refused with a stated reason."""

    def setUp(self):
        self._temp = TemporaryDirectory()
        self.root = Path(self._temp.name)
        self.run = make_repo(self.root)
        self.addCleanup(self._temp.cleanup)

    def problems(self, doc):
        found, _rows = gate.verify(doc, self.root)
        return found

    def test_an_honest_empty_manifest_holds(self):
        self.assertEqual([], self.problems(document(self.root)))

    def test_a_row_without_retained_bytes_is_refused(self):
        doc = document(self.root, [binding(self.root)])
        (self.root / ARTIFACT).unlink()
        self.assertIn("not present in this tree", " ".join(self.problems(doc)))

    def test_a_digest_that_drifted_is_refused(self):
        row = binding(self.root, artifact={"sha256": "0" * 64})
        self.assertIn("digest mismatch", " ".join(self.problems(document(self.root, [row]))))

    def test_a_byte_count_that_drifted_is_refused(self):
        row = binding(self.root)
        row["artifact"] = {**row["artifact"], "bytes": row["artifact"]["bytes"] + 1}
        self.assertIn("byte count is recorded as", " ".join(self.problems(document(self.root,
                                                                                [row]))))

    def test_an_untracked_artifact_is_not_an_in_tree_binding(self):
        untracked = Path("artifacts/unretained.json")
        (self.root / untracked).write_text('{"verdict": "PASS"}\n', encoding="utf-8",
                                           newline="\n")
        row = binding(self.root, artifact={"path": untracked.as_posix(),
                                           "sha256": digest(self.root, untracked),
                                           "bytes": (self.root / untracked).stat().st_size,
                                           "git_blob": None})
        joined = " ".join(self.problems(document(self.root, [row])))
        self.assertIn("not tracked by git", joined)
        self.assertIn("not a git object id", joined)

    def test_a_git_object_id_cannot_stand_in_for_a_sha256(self):
        row = binding(self.root)
        row["artifact"] = {**row["artifact"], "sha256": row["artifact"]["git_blob"]}
        self.assertIn("malformed SHA-256", " ".join(self.problems(document(self.root, [row]))))

    def test_a_verdict_the_author_types_and_the_artifact_denies_is_refused(self):
        joined = " ".join(self.problems(document(self.root, [binding(self.root,
                                                                    verdict="FAIL")])))
        self.assertIn("carries verdict='PASS'", joined)
        self.assertIn("the binding states 'FAIL'", joined)

    def test_a_verdict_with_no_field_to_read_it_from_is_refused(self):
        row = binding(self.root, verdict_field="")
        self.assertIn("carries no value at", " ".join(self.problems(document(self.root, [row]))))

    def test_an_executed_verdict_without_an_instant_is_refused(self):
        row = binding(self.root, executed_at="")
        self.assertIn("requires a UTC `executed_at` instant",
                      " ".join(self.problems(document(self.root, [row]))))

    def test_a_non_json_artifact_cannot_carry_a_verdict(self):
        opaque = Path("artifacts/blob.bin")
        (self.root / opaque).write_bytes(b"\x00\x01\x02")
        self.run("add", "-A")
        self.run("commit", "-q", "-m", "opaque artifact")
        row = binding(self.root, artifact={"path": opaque.as_posix(),
                                           "sha256": digest(self.root, opaque),
                                           "bytes": (self.root / opaque).stat().st_size,
                                           "git_blob": blob(self.root, opaque)})
        self.assertIn("is not readable JSON", " ".join(self.problems(document(self.root, [row]))))

    def test_a_summary_edited_to_disagree_with_its_rows_is_refused(self):
        doc = document(self.root, [binding(self.root)])
        doc["counts"] = {**doc["counts"], "executed_verdicts": 0}
        self.assertIn("counts.executed_verdicts is recorded as 0",
                      " ".join(self.problems(doc)))

    def test_a_status_no_row_supports_is_refused(self):
        doc = document(self.root)
        doc["status"] = "BINDINGS_ATTESTED"
        self.assertIn("the binding rows support 'NO_BINDING_ATTESTED'",
                      " ".join(self.problems(doc)))

    def test_an_empty_manifest_that_names_a_binding_is_refused(self):
        """The exact forgery the mandate fears: asserted evidence integrity with no rows."""
        doc = document(self.root)
        doc["counts"] = {**doc["counts"], "bindings": 12, "executed_verdicts": 12,
                         "distinct_obligations": 12, "unbound_obligations": 0}
        self.assertIn("bindings is recorded as 12", " ".join(self.problems(doc)))

    def test_the_law_block_cannot_be_thinned(self):
        doc = document(self.root)
        doc["law"] = [doc["law"][0]]
        self.assertIn("dropped one of the invariants", " ".join(self.problems(doc)))

    def test_a_revision_outside_the_checkout_is_refused(self):
        other = TemporaryDirectory()
        self.addCleanup(other.cleanup)
        other_root = Path(other.name) / "other"
        other_root.mkdir()
        other_run = make_repo(other_root)
        # Two repos with identical bytes and identical commit metadata hash to the same
        # revision, which would make this fixture prove nothing. Diverge the content.
        (other_root / "divergence.txt").write_text("a different lineage\n", encoding="utf-8",
                                                  newline="\n")
        other_run("add", "-A")
        other_run("commit", "-q", "-m", "the other repository moves on")
        self.assertNotEqual(revision(self.root), revision(other_root),
                            "the fixture collapsed to one revision; the test would pass on nothing")
        row = binding(self.root, produced_by={"revision": revision(other_root)})
        self.assertIn("does not resolve to a commit in this repository",
                      " ".join(self.problems(document(self.root, [row]))))

    def test_a_revision_that_exists_but_is_not_an_ancestor_is_refused(self):
        """The lineage limb of the same rule: an orphaned commit resolves but is not history."""
        (self.root / "onward.txt").write_text("a commit HEAD will not carry\n", encoding="utf-8",
                                             newline="\n")
        self.run("add", "-A")
        self.run("commit", "-q", "-m", "onward")
        onward = revision(self.root)
        self.run("reset", "-q", "--hard", "HEAD~1")
        self.assertEqual(0, subprocess.run(("git", "cat-file", "-e", onward + "^{commit}"),
                                          cwd=str(self.root), capture_output=True).returncode)
        row = binding(self.root, produced_by={"revision": onward})
        self.assertIn("is outside the lineage of this checkout",
                      " ".join(self.problems(document(self.root, [row]))))

    def test_a_run_url_naming_a_different_run_is_refused(self):
        row = binding(self.root, produced_by={"url": "https://example.invalid/actions/runs/9"})
        self.assertIn("url does not name run 123456",
                      " ".join(self.problems(document(self.root, [row]))))

    def test_a_workflow_that_does_not_exist_is_refused(self):
        row = binding(self.root, produced_by={"workflow": ".github/workflows/absent.yml"})
        self.assertIn("is not a file in the tree",
                      " ".join(self.problems(document(self.root, [row]))))

    def test_an_obligation_outside_the_controlled_register_is_refused(self):
        row = binding(self.root, obligation_id="ZARC-VER-999")
        self.assertIn("is not one of the 21 controlled obligations",
                      " ".join(self.problems(document(self.root, [row]))))

    def test_a_verdict_outside_the_vocabulary_is_refused(self):
        row = binding(self.root, verdict="PASSED!")
        self.assertIn("outside ['PASS', 'FAIL', 'BLOCKED', 'ERROR', 'NOT RUN']",
                      " ".join(self.problems(document(self.root, [row]))))

    def test_a_duplicate_binding_identity_is_refused(self):
        row = binding(self.root)
        self.assertIn("one id attests one artifact",
                      " ".join(self.problems(document(self.root, [row, copy.deepcopy(row)]))))

    def test_an_absolute_or_escaping_artifact_path_is_refused(self):
        for path in ("/etc/passwd", "../../outside.json", ""):
            with self.subTest(path=path):
                row = binding(self.root, artifact={"path": path, "sha256": None, "bytes": None,
                                                  "git_blob": None})
                self.assertIn("is not a repository-relative path",
                              " ".join(self.problems(document(self.root, [row]))))

    def test_undeclared_keys_in_a_binding_record_are_refused(self):
        row = binding(self.root)
        row["artifact"] = {**row["artifact"], "confidence": "high"}
        row["produced_by"] = {**row["produced_by"], "actor": "agent"}
        joined = " ".join(self.problems(document(self.root, [row])))
        self.assertIn("artifact record carries undeclared keys", joined)
        self.assertIn("produced_by record carries undeclared keys", joined)

    def test_a_missing_binding_key_is_refused(self):
        row = {key: value for key, value in binding(self.root).items() if key != "produced_by"}
        joined = " ".join(self.problems(document(self.root, [row])))
        self.assertIn("binding omits the required key 'produced_by'", joined)

    def test_a_foreign_schema_is_refused(self):
        doc = document(self.root)
        doc["schema"] = "zarc.something-else/1"
        self.assertIn("declares schema", " ".join(self.problems(doc)))

    def test_a_basis_commit_that_does_not_resolve_is_refused(self):
        doc = document(self.root)
        doc["basis"] = {**doc["basis"], "repository_commit": "f" * 40}
        self.assertIn("basis.repository_commit", " ".join(self.problems(doc)))

    def test_a_basis_tree_that_is_not_the_commit_tree_is_refused(self):
        doc = document(self.root)
        doc["basis"] = {**doc["basis"], "repository_tree": "e" * 40}
        self.assertIn("does not equal the tree of basis.repository_commit",
                      " ".join(self.problems(doc)))


@unittest.skipUnless(have_git(), "git is required to prove an in-tree binding")
class PositiveControlTests(unittest.TestCase):
    """The gate must be capable of saying yes, or it proves nothing."""

    def setUp(self):
        self._temp = TemporaryDirectory()
        self.root = Path(self._temp.name)
        self.run = make_repo(self.root)
        self.addCleanup(self._temp.cleanup)
        self.source_binding = {**binding(self.root), "artifact": {"path": ARTIFACT.as_posix()}}

    def test_a_binding_the_bytes_support_is_accepted(self):
        problems, bindings = gate.verify(document(self.root, [binding(self.root)]), self.root)
        self.assertEqual([], problems, "\n".join(problems))
        self.assertEqual(1, len(bindings))

    def test_a_not_run_binding_needs_no_verdict_field_or_instant(self):
        row = binding(self.root, verdict="NOT RUN", verdict_field="", executed_at="")
        self.assertEqual([], gate.verify(document(self.root, [row]), self.root)[0])

    def test_record_derives_the_identity_fields_it_refuses_to_trust(self):
        doc = gate.build(self.root, {"schema": gate.INPUT_SCHEMA,
                                     "bindings": [self.source_binding]})
        self.assertEqual(digest(self.root, ARTIFACT), doc["bindings"][0]["artifact"]["sha256"])
        self.assertEqual(blob(self.root, ARTIFACT), doc["bindings"][0]["artifact"]["git_blob"])
        self.assertEqual((self.root / ARTIFACT).stat().st_size, doc["bindings"][0]["artifact"]["bytes"])
        self.assertEqual("BINDINGS_ATTESTED", doc["status"])
        self.assertEqual([], gate.verify(doc, self.root)[0])

    def test_record_refuses_an_input_that_asserts_its_own_digest(self):
        with self.assertRaises(ValueError) as caught:
            gate.build(self.root, {"schema": gate.INPUT_SCHEMA, "bindings": [binding(self.root)]})
        self.assertIn("the producer computes it from bytes", str(caught.exception))

    def test_record_refuses_a_binding_to_bytes_that_are_not_there(self):
        with self.assertRaises(ValueError) as caught:
            gate.build(self.root, {"schema": gate.INPUT_SCHEMA,
                                   "bindings": [{**self.source_binding,
                                                 "artifact": {"path": "artifacts/absent.json"}}]})
        self.assertIn("refusing to record a digest", str(caught.exception))

    def test_record_refuses_a_foreign_input_schema(self):
        with self.assertRaises(ValueError) as caught:
            gate.build(self.root, {"schema": gate.SCHEMA, "bindings": []})
        self.assertIn("expected 'zarc.ci-artifact-manifest-input/1'", str(caught.exception))

    def test_record_without_a_source_writes_the_empty_state(self):
        code, output = quiet(["--record", "--root", str(self.root)])
        self.assertEqual(0, code, output)
        self.assertIn("NO_BINDING_ATTESTED; 0 bindings", output)
        doc = json.loads((self.root / gate.MANIFEST_REL).read_text(encoding="utf-8"))
        self.assertEqual([], doc["bindings"])
        raw = (self.root / gate.MANIFEST_REL).read_bytes()
        self.assertIn(b"\n", raw)
        self.assertNotIn(b"\r\n", raw, "a generated register must not inherit the checkout "
                                      "line-ending configuration")

    def test_record_from_a_source_then_check_agrees(self):
        source = self.root / "input.json"
        source.write_text(json.dumps({"schema": gate.INPUT_SCHEMA,
                                      "bindings": [self.source_binding]}, indent=2),
                          encoding="utf-8")
        code, output = quiet(["--record", "--source", str(source), "--root", str(self.root)])
        self.assertEqual(0, code, output)
        self.assertIn("BINDINGS_ATTESTED; 1 bindings", output)
        code, output = quiet(["--check", "--root", str(self.root)])
        self.assertEqual(0, code, output)
        self.assertIn("1/21 obligations bound", output)

    def test_check_fails_once_the_bound_artifact_drifts(self):
        source = self.root / "input.json"
        source.write_text(json.dumps({"schema": gate.INPUT_SCHEMA,
                                      "bindings": [self.source_binding]}, indent=2),
                          encoding="utf-8")
        self.assertEqual(0, quiet(["--record", "--source", str(source),
                                  "--root", str(self.root)])[0])
        (self.root / ARTIFACT).write_text(json.dumps({"verdict": "BLOCKED"}) + "\n",
                                         encoding="utf-8", newline="\n")
        self.run("add", "-A")
        self.run("commit", "-q", "-m", "artifact rewritten after retention")
        code, output = quiet(["--check", "--root", str(self.root)])
        self.assertEqual(1, code)
        self.assertIn("digest mismatch", output)

    def test_a_refused_record_leaves_the_committed_manifest_untouched(self):
        quiet(["--record", "--root", str(self.root)])
        target = self.root / gate.MANIFEST_REL
        before = target.read_text(encoding="utf-8")
        with self.assertRaises(ValueError) as caught:
            gate.main(["--record", "--root", str(self.root),
                       "--source", str(self.root / "absent-input.json")])
        self.assertIn("is not a file; refusing to record", str(caught.exception))
        self.assertEqual(before, target.read_text(encoding="utf-8"))

    def test_verified_bindings_refuses_a_manifest_that_claims_what_it_cannot_show(self):
        target = self.root / gate.MANIFEST_REL
        target.parent.mkdir(parents=True, exist_ok=True)
        forged = document(self.root, [binding(self.root, artifact={"sha256": "0" * 64})])
        target.write_text(gate.render(forged), encoding="utf-8", newline="\n")
        with self.assertRaises(ValueError) as caught:
            gate.verified_bindings(self.root)
        self.assertIn("does not hold", str(caught.exception))

    def test_verified_bindings_refuses_two_bindings_for_one_obligation(self):
        target = self.root / gate.MANIFEST_REL
        target.parent.mkdir(parents=True, exist_ok=True)
        first = binding(self.root)
        second = {**copy.deepcopy(first), "binding_id": "run-2-" + OBLIGATION}
        target.write_text(gate.render(document(self.root, [first, second])), encoding="utf-8",
                         newline="\n")
        with self.assertRaises(ValueError) as caught:
            gate.verified_bindings(self.root)
        self.assertIn("more than one verified binding for one obligation", str(caught.exception))

    def test_verified_bindings_is_empty_outside_a_repository(self):
        """A copy of the tree without git can prove nothing: it must say none, not raise."""
        stray = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, stray, True)
        (stray / gate.MANIFEST_REL.parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(gate.ROOT / gate.MANIFEST_REL, stray / gate.MANIFEST_REL)
        self.assertEqual({}, gate.verified_bindings(stray))

    def test_verified_bindings_is_empty_when_the_manifest_is_absent(self):
        self.assertEqual({}, gate.verified_bindings(self.root))

    def test_the_rtm_evidence_cells_stay_fail_closed_without_a_binding(self):
        cells = master_rtm.evidence_cells({}, OBLIGATION)
        self.assertEqual("NOT RUN", cells["actual_result"])
        self.assertEqual("MISSING", cells["evidence_status"])
        self.assertNotIn("verification_status", cells,
                         "one retained artifact is a binding, not a verified requirement")
        for key, value in cells.items():
            if key not in ("actual_result", "evidence_status"):
                self.assertEqual("-", value, f"{key} must stay the sentinel without a binding")

    def test_the_rtm_evidence_cells_transcribe_only_verified_fields(self):
        row = binding(self.root)
        cells = master_rtm.evidence_cells({OBLIGATION: row}, OBLIGATION)
        self.assertEqual(row["verdict"], cells["actual_result"])
        self.assertEqual(row["artifact"]["path"], cells["evidence_location"])
        self.assertEqual(row["artifact"]["sha256"], cells["evidence_checksum"])
        self.assertEqual(row["produced_by"]["revision"], cells["tested_commit_sha"])
        self.assertEqual("VALID", cells["evidence_status"])


class LawTextTests(unittest.TestCase):
    """The refusal reasons quoted above must remain the reasons the code gives."""

    def test_the_law_and_limitations_are_non_empty_and_distinct(self):
        self.assertEqual(6, len(gate.LAW))
        self.assertEqual(3, len(gate.LIMITATIONS))
        self.assertEqual(len(set(gate.LAW)), len(gate.LAW))
        self.assertFalse(set(gate.LAW) & set(gate.LIMITATIONS))

    def test_the_producer_never_uses_assert(self):
        body = Path(gate.__file__).read_text(encoding="utf-8").split('"""', 2)[2]
        self.assertNotIn("assert ", body, "python -O strips assert; a gate under "
                                        "src/engineering must require() instead")

    def test_the_controlled_obligation_count_is_measured_not_assumed(self):
        self.assertEqual(428, len(gate.controlled_obligations(gate.ROOT)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
