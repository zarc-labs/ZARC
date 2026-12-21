# SPDX-License-Identifier: Apache-2.0
"""The every-file review register must describe the tree it is checked out at.

Issue #1226 WP24 asked for a revision-bound every-file review record. The estate had one
at ``docs/governance/audit-snapshots/2026-12-16-exact-main-review-register.json``, and no
reader: measured against ``963d1cf8`` it left 221 tracked paths unrowed and named 23 paths
that no longer exist, while its own path was cited as release evidence. A register nobody
executes cannot support any claim.

These tests give it an executor. They run the published register through the gate, replay
the measured drift to prove the gate detects that exact shape of failure, and build
synthetic trees in which one currency hole at a time is opened, requiring the gate to name
that hole. A tampered register the gate still calls current is not a gate.

Run with ``PYTHONPATH=src`` from the worktree root (editable-install hazard).
"""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from engineering.tooling.governance import review_register as gate

ROOT = Path(__file__).resolve().parents[1]
PRIOR = gate.PRIOR_REGISTER
REGISTER = gate.REGISTER
FIXTURE_PRIOR = "prior.json"
FIXTURE_REGISTER = "register.json"

def git(root, *args):
    """Git stdout as text; a failing call is an error, never an empty answer."""
    return subprocess.run(["git", "-C", str(root), *args], stdin=subprocess.DEVNULL,
                          capture_output=True, check=True).stdout.decode("utf-8").strip()


def blob(root, spec):
    """Exact tracked bytes, newline included: `git()` strips, which would hide a tail."""
    return subprocess.run(["git", "-C", str(root), "cat-file", "blob", spec],
                          stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout.decode("utf-8")


def report(root, register, tip="HEAD"):
    """(kind -> count, findings) for one gate run, so a case asserts on what fired."""
    findings, counts = gate.check(root, register, tip)
    return {item["kind"]: item["count"] for item in findings}, findings, counts


def example(findings, kind):
    return next(item["examples"] for item in findings if item["kind"] == kind)


def fixture_prior(rows):
    """A minimal valid earlier register: path, blob, bytes, mode, delta, scope."""
    columns = gate.COLUMNS[:4] + [gate.delta_column("2026-01-01")] + gate.COLUMNS[5:]
    return {"schema": gate.SCHEMA, "scope": gate.SCOPE, "repository": gate.REPOSITORY,
            "source_commit": "0" * 40, "tree_api_reported_identity": "0" * 40,
            "date": "2026-01-01", "limitations": [], "inputs": [], "summary": {},
            "removed_paths": [], "file_columns": columns, "files": rows}


def edit_register(root, register, mutate):
    """Rewrite a committed register one way, then commit the tampering."""
    document = json.loads(git(root, "cat-file", "blob", f"HEAD:{register}"))
    mutate(document)
    (root / register).write_text(gate.render(document), encoding="utf-8")
    git(root, "add", "-A")
    return git(root, "commit", "-q", "-m", "tampered register")


class PublishedRegisterTests(unittest.TestCase):
    """The record in the tree, checked against the tree."""

    def test_published_register_is_current_with_the_tip(self):
        _, findings, counts = report(ROOT, REGISTER)
        self.assertEqual([], findings,
                         "published review register is out of step with HEAD: "
                         + json.dumps(findings, indent=1)[:4000])
        self.assertEqual([], counts["skips"], "a currency check that silently skipped is no pass")
        self.assertGreater(counts["rows"], 2000, "the register no longer covers the whole tree")

    def test_published_register_covers_every_tracked_path(self):
        tracked = gate.tracked_tree(ROOT, "HEAD")[1]
        rows = {row[0] for row in json.loads(
            git(ROOT, "cat-file", "blob", f"HEAD:{REGISTER}"))["files"]}
        self.assertEqual(set(tracked) - {REGISTER}, rows,
                         "a tracked path has no row, or a row names no path")

    def test_published_register_is_reproducible_from_its_declared_identity(self):
        """Whatever a register binds to, the generator must reproduce its bytes from it."""
        published = blob(ROOT, f"HEAD:{REGISTER}")
        document = json.loads(published)
        prior = document["inputs"][0]["path"]
        binding = document.get("revision_binding") or gate.COMMIT_BINDING
        # A tree-bound register names no commit: its identity is the tree carrying the file,
        # which is HEAD here. A commit-bound register reproduces the commit it names.
        source = document["source_commit"] if binding == gate.COMMIT_BINDING else "HEAD"
        self.assertEqual(published,
                         gate.render(gate.build(ROOT, source, document["date"], prior,
                                                REGISTER, binding)),
                         "the published register is not what the generator derives from the "
                         f"{binding} identity it declares")

    def test_recorded_digests_match_the_objects_under_review(self):
        tracked = gate.tracked_tree(ROOT, "HEAD")[1]
        for row in json.loads(git(ROOT, "cat-file", "blob", f"HEAD:{REGISTER}"))["files"]:
            with self.subTest(path=row[0]):
                self.assertEqual(tracked[row[0]][1], row[1], "recorded blob is not the tree's")

    def test_scope_vocabulary_is_the_published_one(self):
        """No new disposition words: the columns and enums stay the historical ones."""
        historical = json.loads(git(ROOT, "cat-file", "blob", f"HEAD:{PRIOR}"))
        self.assertEqual(historical["file_columns"][:4], gate.COLUMNS[:4])
        self.assertEqual({"UNCHANGED", "CHANGED", "ADDED"}, {row[4] for row in historical["files"]})
        self.assertEqual(set(gate.SCOPES), {row[5] for row in historical["files"]})
        self.assertEqual(historical["schema"], gate.SCHEMA)
        self.assertEqual(historical["scope"], gate.SCOPE)

    def test_register_carries_no_reviewer_or_acceptance_disposition(self):
        summary = json.loads(git(ROOT, "cat-file", "blob", f"HEAD:{REGISTER}"))["summary"]
        self.assertEqual(gate.APPROVAL, summary["approval"])
        self.assertIs(False, summary["semantic_review_complete"])

    def test_every_content_scope_traces_to_an_unchanged_earlier_row(self):
        """The register may only repeat a scope an earlier register recorded for the same bytes."""
        register = json.loads(git(ROOT, "cat-file", "blob", f"HEAD:{REGISTER}"))
        earlier = json.loads(git(ROOT, "cat-file", "blob", f"HEAD:{register['inputs'][0]['path']}"))
        before = {row[0]: row[1] for row in earlier["files"] if row[5] == gate.CONTENT_ACCESSED}
        claimed = [row for row in register["files"] if row[5] == gate.CONTENT_ACCESSED]
        for row in claimed:
            with self.subTest(path=row[0]):
                self.assertEqual(before.get(row[0]), row[1],
                                 "a content scope does not trace to an identical earlier row")
        self.assertEqual(len(claimed), len({row[0] for row in claimed}))
        self.assertLess(len(claimed), len(register["files"]),
                        "every row claiming content review would contradict the limitation text")

    def test_gate_reports_the_measured_drift_it_was_written_for(self):
        """Replay the estate defect: the historical register against the measured base."""
        try:
            git(ROOT, "rev-parse", "--verify", f"{gate.BASE_REVISION}^{{commit}}")
        except subprocess.CalledProcessError:
            self.skipTest("the measured base revision is absent from this clone")
        counts, findings, _ = report(ROOT, PRIOR, gate.BASE_REVISION)
        # 221 tracked paths had no row. One of them is that register's own path, which no
        # manifest can carry, so the gate reports the remaining 220 as unrowed content.
        self.assertEqual(gate.MISSING_AT_BASE - 1, counts["TRACKED_PATH_WITHOUT_ROW"])
        self.assertEqual(gate.STALE_AT_BASE, counts["ROW_NAMES_ABSENT_PATH"])
        self.assertGreater(counts["RECORDED_DIGEST_STALE"], 0, "edited files went unreported")
        self.assertEqual(0, counts.get("ROWS_NOT_EQUAL_TO_DECLARED_TREE", 0),
                         "the historical register was accurate for the revision it named")


class SyntheticTreeTests(unittest.TestCase):
    """One currency hole at a time, which the gate must name and nothing else."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        git(self.root, "init", "-q")
        git(self.root, "config", "user.name", "Register fixture")
        git(self.root, "config", "user.email", "fixture@example.invalid")

    def commit(self, message):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)
        return git(self.root, "rev-parse", "HEAD")

    def seed(self):
        """Four paths, a hand-built prior register over them, then the derived register.

        The derived register is committed one commit after the revision it names, which is
        how it can describe every path in that revision without describing itself.
        """
        (self.root / "keep.py").write_text("value = 1\n", encoding="utf-8")
        (self.root / "edited.py").write_text("value = 1\n", encoding="utf-8")
        (self.root / "dropped.py").write_text("value = 3\n", encoding="utf-8")
        (self.root / "content.md").write_text("# Title\n\nBody.\n", encoding="utf-8")
        self.commit("four paths")
        tracked = gate.tracked_tree(self.root, "HEAD")[1]
        rows = []
        for path in sorted(tracked):
            mode, blob, size = tracked[path]
            scope = gate.CONTENT_ACCESSED if path == "content.md" else gate.METADATA_ONLY
            rows.append([path, blob, size, mode, gate.UNCHANGED, scope])
        (self.root / FIXTURE_PRIOR).write_text(gate.render(fixture_prior(rows)), encoding="utf-8")
        base = self.commit("prior register")
        gate.write(self.root, base, "2026-02-02", FIXTURE_REGISTER, FIXTURE_PRIOR)
        self.commit("review register")
        return base

    def assert_clean(self, register=FIXTURE_REGISTER):
        counts, findings, stats = report(self.root, register)
        self.assertEqual([], findings, json.dumps(findings, indent=1)[:3000])
        self.assertEqual([], stats["skips"], "a currency check that silently skipped is no pass")
        return stats

    def test_generated_register_passes_on_a_matching_tree(self):
        self.seed()
        stats = self.assert_clean()
        # keep.py, edited.py, dropped.py, content.md and prior.json; the register omits only itself.
        self.assertEqual(5, stats["rows"], "the register must row every path but itself")
        self.assertEqual(1, stats["content_accessed"])

    def test_unrowed_path_is_reported(self):
        self.seed()
        (self.root / "added.py").write_text("value = 9\n", encoding="utf-8")
        self.commit("adds a path")
        counts, findings, _ = report(self.root, FIXTURE_REGISTER)
        self.assertEqual(["added.py"], example(findings, "TRACKED_PATH_WITHOUT_ROW"))
        self.assertEqual(1, counts["TRACKED_PATH_WITHOUT_ROW"])
        self.assertEqual(0, counts.get("ROW_NAMES_ABSENT_PATH", 0))

    def test_row_without_a_path_is_reported(self):
        self.seed()
        (self.root / "dropped.py").unlink()
        self.commit("removes a path")
        counts, findings, _ = report(self.root, FIXTURE_REGISTER)
        self.assertEqual(["dropped.py"], example(findings, "ROW_NAMES_ABSENT_PATH"))
        self.assertEqual(0, counts.get("TRACKED_PATH_WITHOUT_ROW", 0))

    def test_edited_bytes_make_the_declared_revision_stale(self):
        self.seed()
        (self.root / "edited.py").write_text("value = 42\n", encoding="utf-8")
        self.commit("edits a listed file")
        counts, findings, _ = report(self.root, FIXTURE_REGISTER)
        self.assertEqual(["edited.py"], example(findings, "RECORDED_DIGEST_STALE"))
        self.assertEqual(1, counts["RECORDED_DIGEST_STALE"])
        for kind in ("TRACKED_PATH_WITHOUT_ROW", "ROW_NAMES_ABSENT_PATH"):
            self.assertEqual(0, counts.get(kind, 0), f"{kind} fired on a byte edit")

    def test_regeneration_after_a_change_clears_the_gate(self):
        """A follow-up snapshot for the new tip passes; the superseded one stays history."""
        self.seed()
        (self.root / "edited.py").write_text("value = 42\n", encoding="utf-8")
        tip = self.commit("edits a listed file")
        self.assertNotEqual([], report(self.root, FIXTURE_REGISTER)[0])
        successor = "register-next.json"
        (self.root / successor).write_text(gate.render(gate.build(
            self.root, tip, "2026-02-03", FIXTURE_PRIOR, successor)), encoding="utf-8")
        self.commit("regenerates")
        self.assert_clean(successor)
        self.assertIn("RECORDED_DIGEST_STALE", report(self.root, FIXTURE_REGISTER)[0])

    def test_inherited_scope_survives_only_identical_bytes(self):
        """A scope follows the bytes: identical inherits, changed falls back."""
        base = self.seed()
        document = json.loads(gate.render(gate.build(
            self.root, base, "2026-02-02", FIXTURE_PRIOR, FIXTURE_REGISTER)))
        scopes = {row[0]: (row[4], row[5]) for row in document["files"]}
        self.assertEqual((gate.UNCHANGED, gate.CONTENT_ACCESSED), scopes["content.md"])
        self.assertEqual((gate.UNCHANGED, gate.METADATA_ONLY), scopes["keep.py"])
        self.assertEqual((gate.ADDED, gate.METADATA_ONLY), scopes[FIXTURE_PRIOR],
                         "a path the prior register never listed cannot be reviewed")
        self.assertEqual(1, document["summary"]["content_accessed"])
        self.assertIs(False, document["summary"]["semantic_review_complete"])
        (self.root / "content.md").write_text("# Title\n\nRewritten.\n", encoding="utf-8")
        moved = self.commit("edits the reviewed path")
        rebuilt = json.loads(gate.render(gate.build(
            self.root, moved, "2026-02-03", FIXTURE_PRIOR, "register-next.json")))
        after = {row[0]: (row[4], row[5]) for row in rebuilt["files"]}
        self.assertEqual((gate.CHANGED, gate.METADATA_ONLY), after["content.md"],
                         "a content scope survived a byte change")
        self.assertEqual(0, rebuilt["summary"]["content_accessed"],
                         "the count still advertises a scope the bytes no longer support")

    def test_invented_content_scope_is_reported(self):
        self.seed()
        edit_register(self.root, FIXTURE_REGISTER, lambda document: [
            row.__setitem__(5, gate.CONTENT_ACCESSED) for row in document["files"]
            if row[0] == "keep.py"])
        counts, findings, _ = report(self.root, FIXTURE_REGISTER)
        self.assertEqual(["keep.py"], example(findings, "CONTENT_SCOPE_UNSUPPORTED"))
        self.assertEqual(1, counts["CONTENT_SCOPE_UNSUPPORTED"])

    def test_overclaimed_completeness_is_reported(self):
        self.seed()
        edit_register(self.root, FIXTURE_REGISTER, lambda document: document["summary"].update(
            {"semantic_review_complete": True}))
        counts, _, _ = report(self.root, FIXTURE_REGISTER)
        self.assertIn("SEMANTIC_REVIEW_OVERCLAIMED", counts)

    def test_undeclared_scope_token_is_reported(self):
        self.seed()
        edit_register(self.root, FIXTURE_REGISTER, lambda document: [
            row.__setitem__(5, "REVIEWED") for row in document["files"] if row[0] == "keep.py"])
        counts, findings, _ = report(self.root, FIXTURE_REGISTER)
        self.assertEqual(1, counts["REVIEW_SCOPE_UNDECLARED"])
        self.assertEqual(["keep.py"], example(findings, "REVIEW_SCOPE_UNDECLARED"))

    def test_register_row_for_itself_is_reported(self):
        self.seed()
        edit_register(self.root, FIXTURE_REGISTER, lambda document: document["files"].append(
            [FIXTURE_REGISTER, "a" * 40, 1, "100644", gate.ADDED, gate.METADATA_ONLY]))
        counts, _, _ = report(self.root, FIXTURE_REGISTER)
        self.assertIn("REGISTER_DESCRIBES_ITSELF", counts)

    def test_miscounted_summary_is_reported(self):
        self.seed()
        edit_register(self.root, FIXTURE_REGISTER, lambda document: document["summary"].update(
            {"tracked": 9999}))
        counts, findings, _ = report(self.root, FIXTURE_REGISTER)
        self.assertEqual(1, counts["SUMMARY_FIELD_STALE"])
        self.assertEqual(["tracked"], example(findings, "SUMMARY_FIELD_STALE"))

    def test_unreadable_register_refuses_instead_of_passing(self):
        self.seed()
        with self.assertRaises(gate.Refused):
            gate.check(self.root, "absent.json", "HEAD")

    def test_write_refuses_to_rewrite_a_differing_dated_snapshot(self):
        """Identical bytes again is allowed; a different answer for a published name is not."""
        self.seed()
        gate.write(self.root, git(self.root, "rev-parse", "HEAD~1"), "2026-02-02",
                   FIXTURE_REGISTER, FIXTURE_PRIOR)
        (self.root / "extra.py").write_text("value = 5\n", encoding="utf-8")
        moved = self.commit("adds a path")
        with self.assertRaises(gate.Refused):
            gate.write(self.root, moved, "2026-02-02", FIXTURE_REGISTER, FIXTURE_PRIOR)
        gate.write(self.root, moved, "2026-02-02", FIXTURE_REGISTER, FIXTURE_PRIOR, replace=True)
        self.commit("regenerates in place")
        self.assert_clean()

    def test_delta_column_names_the_baseline_it_compares_to(self):
        """The column is derived from the prior register, so it cannot outlive its baseline."""
        self.assertEqual("delta_from_2026_12_16", gate.delta_column("2026-12-16"))
        with self.assertRaises(gate.Refused):
            gate.delta_column("main")
        base = self.seed()
        rebuilt = json.loads(gate.render(gate.build(
            self.root, base, "2026-02-02", FIXTURE_PRIOR, FIXTURE_REGISTER)))
        self.assertEqual("delta_from_2026_01_01", rebuilt["file_columns"][4],
                         "the column must name the baseline the rows were computed against")
        edit_register(self.root, FIXTURE_REGISTER, lambda document: document[
            "file_columns"].__setitem__(4, "delta_from_1999_01_01"))
        counts = report(self.root, FIXTURE_REGISTER)[0]
        self.assertIn("DELTA_COLUMN_NAMES_WRONG_BASELINE", counts)

    def test_mode_change_is_reported_as_shape_drift(self):
        self.seed()
        (self.root / "keep.py").chmod(0o755)
        git(self.root, "update-index", "--chmod=+x", "keep.py")
        self.commit("re-modes a path")
        counts, _, _ = report(self.root, FIXTURE_REGISTER)
        self.assertEqual(1, counts["RECORDED_SHAPE_STALE"])


class TreeBindingTests(unittest.TestCase):
    """A register bound to a tree, so one commit can carry a change and its register.

    The estate's friction is measured, not assumed: 24 of the last 60 non-merge commits on
    `main` touch only `docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json`,
    because `--write` could only derive rows from a commit that already existed. These cases
    publish from the staged index instead, and then hold the new binding to the same refusals:
    a tree-bound register must still fail on bytes it does not describe, and must still be
    unable to attest anything it invented.
    """

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        git(self.root, "init", "-q")
        git(self.root, "config", "user.name", "Register fixture")
        git(self.root, "config", "user.email", "fixture@example.invalid")

    def commit(self, message):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)
        return git(self.root, "rev-parse", "HEAD")

    def seed(self):
        """A commit-bound register over three paths, exactly as the old flow published one."""
        (self.root / "keep.py").write_text("value = 1\n", encoding="utf-8")
        (self.root / "edited.py").write_text("value = 1\n", encoding="utf-8")
        (self.root / "content.md").write_text("# Title\n\nBody.\n", encoding="utf-8")
        base = self.commit("three paths")
        tracked = gate.tracked_tree(self.root, "HEAD")[1]
        rows = []
        for path in sorted(tracked):
            mode, blob, size = tracked[path]
            scope = gate.CONTENT_ACCESSED if path == "content.md" else gate.METADATA_ONLY
            rows.append([path, blob, size, mode, gate.UNCHANGED, scope])
        (self.root / FIXTURE_PRIOR).write_text(gate.render(fixture_prior(rows)), encoding="utf-8")
        origin = self.commit("prior register")
        gate.write(self.root, origin, "2026-02-02", FIXTURE_REGISTER, FIXTURE_PRIOR)
        self.commit("commit-bound review register")
        return base, origin

    def publish_staged(self, date="2026-02-03"):
        """The new flow: stage everything, then re-publish the register from the index."""
        git(self.root, "add", "-A")
        gate.write(self.root, gate.STAGED, date, FIXTURE_REGISTER, FIXTURE_PRIOR,
                   replace=True, binding=gate.TREE_BINDING)
        git(self.root, "add", "-A")

    def report(self, register=FIXTURE_REGISTER, tip="HEAD"):
        findings, counts = gate.check(self.root, register, tip)
        return {item["kind"]: item["count"] for item in findings}, findings, counts

    def assert_clean(self, register=FIXTURE_REGISTER):
        counts, findings, stats = self.report(register)
        self.assertEqual([], findings, json.dumps(findings, indent=1)[:3000])
        self.assertEqual([], stats["skips"], "a currency check that silently skipped is no pass")
        self.assertEqual(gate.TREE_BINDING, stats["binding"])
        self.assertIsNone(stats["declared"], "a tree-bound register names no commit")
        return stats

    def test_one_commit_carries_a_change_and_its_register(self):
        """The measured win: content and register in one commit, and the gate passes on it."""
        self.seed()
        (self.root / "edited.py").write_text("value = 42\n", encoding="utf-8")
        (self.root / "arrived.py").write_text("value = 7\n", encoding="utf-8")
        self.publish_staged()
        git(self.root, "commit", "-q", "-m", "one commit")
        touched = git(self.root, "show", "--pretty=", "--name-only", "HEAD").splitlines()
        self.assertEqual({"edited.py", "arrived.py", FIXTURE_REGISTER}, set(touched),
                         "the register re-publication did not land in the content commit")
        self.assertEqual(1, int(git(self.root, "rev-list", "--count", "HEAD~1..HEAD")))
        stats = self.assert_clean()
        self.assertEqual(5, stats["rows"],
                         "keep.py, edited.py, arrived.py, content.md and prior.json")
        self.assertEqual(1, stats["content_accessed"])

    def test_tree_binding_declares_no_commit_and_a_different_limitation(self):
        self.seed()
        (self.root / "edited.py").write_text("value = 42\n", encoding="utf-8")
        self.publish_staged()
        git(self.root, "commit", "-q", "-m", "tree-bound register")
        document = json.loads(blob(self.root, f"HEAD:{FIXTURE_REGISTER}"))
        self.assertEqual(gate.TREE_BINDING, document["revision_binding"])
        self.assertIsNone(document["source_commit"])
        self.assertIsNone(document["tree_api_reported_identity"])
        self.assertIn("names no source commit", document["limitations"][0])
        self.assertNotIn("tracked at ", document["limitations"][0],
                         "a tree-bound register still quotes a commit it cannot support")

    def test_tree_bound_register_still_reports_drift(self):
        """No weakening: an unre-published content edit is still drift at the new tip."""
        self.seed()
        self.publish_staged()
        git(self.root, "commit", "-q", "-m", "tree-bound register")
        (self.root / "edited.py").write_text("value = 99\n", encoding="utf-8")
        self.commit("edits a listed file without republishing")
        counts, findings, _ = self.report()
        self.assertEqual(["edited.py"], example(findings, "RECORDED_DIGEST_STALE"))
        self.assertEqual(1, counts["RECORDED_SHAPE_STALE"])

    def test_tree_bound_register_cannot_attest_uncommitted_bytes(self):
        """The fabrication case: rows derived from the index, then a commit of other bytes."""
        self.seed()
        (self.root / "edited.py").write_text("value = 42\n", encoding="utf-8")
        self.publish_staged()
        # Bytes the register never saw enter the tree between publishing and committing.
        (self.root / "late.py").write_text("value = 5\n", encoding="utf-8")
        self.commit("commits a path the published register does not describe")
        counts, findings, _ = self.report()
        self.assertEqual(["late.py"], example(findings, "TRACKED_PATH_WITHOUT_ROW"))
        self.assertEqual(1, counts["TRACKED_PATH_WITHOUT_ROW"])

    def test_tree_bound_register_naming_a_commit_is_reported(self):
        self.seed()
        self.publish_staged()
        git(self.root, "commit", "-q", "-m", "tree-bound register")
        edit_register(self.root, FIXTURE_REGISTER, lambda document: document.update(
            {"source_commit": "f" * 40}))
        counts, findings, _ = self.report()
        self.assertEqual(1, counts["TREE_BOUND_REGISTER_NAMES_A_COMMIT"])
        self.assertEqual("f" * 40, example(findings, "TREE_BOUND_REGISTER_NAMES_A_COMMIT")[0])

    def test_undeclared_binding_token_is_reported(self):
        self.seed()
        self.publish_staged()
        git(self.root, "commit", "-q", "-m", "tree-bound register")
        edit_register(self.root, FIXTURE_REGISTER, lambda document: document.update(
            {"revision_binding": "SIDEWAYS", "source_commit": "e" * 40}))
        counts, findings, _ = self.report()
        self.assertIn("REVISION_BINDING_UNDECLARED", counts)
        self.assertEqual(1, counts["REVISION_BINDING_UNDECLARED"])
        # An unknown token must not silently be read as either real binding.
        self.assertEqual({"REVISION_BINDING_UNDECLARED"}, set(counts),
                         json.dumps(findings, indent=1)[:1500])

    def test_unmerged_index_is_refused_before_any_register_is_written(self):
        self.seed()
        branch = git(self.root, "rev-parse", "--abbrev-ref", "HEAD")
        (self.root / "solo.py").write_text("first\n", encoding="utf-8")
        self.commit("solo side a")
        git(self.root, "checkout", "-q", "-b", "other", "HEAD~1")
        (self.root / "solo.py").write_text("second\n", encoding="utf-8")
        self.commit("solo side b")
        git(self.root, "checkout", "-q", branch)
        merge = subprocess.run(["git", "-C", str(self.root), "merge", "--no-commit", "other"],
                               stdin=subprocess.DEVNULL, capture_output=True)
        self.assertNotEqual(0, merge.returncode, "the fixture no longer produces a conflict")
        with self.assertRaises(gate.Refused):
            gate.staged_tree(self.root)

    def test_write_refuses_a_binding_it_does_not_know(self):
        self.seed()
        with self.assertRaises(gate.Refused):
            gate.build(self.root, "HEAD", "2026-02-03", FIXTURE_PRIOR, FIXTURE_REGISTER,
                       "SIDEWAYS")

    def test_write_refuses_a_source_that_is_not_a_tree(self):
        self.seed()
        with self.assertRaises(gate.Refused):
            gate.build(self.root, "no-such-revision", "2026-02-03", FIXTURE_PRIOR,
                       FIXTURE_REGISTER, gate.TREE_BINDING)

    def test_cli_refuses_a_staged_check_and_two_sources(self):
        """The flags are the interface; a refused call must not be a silent zero."""
        self.seed()
        stdout = io.StringIO()
        with contextlib.redirect_stderr(stdout):
            self.assertEqual(2, gate.main(["--root", str(self.root), "--write", "--staged",
                                           "--tree", "HEAD", "--date", "2026-02-03",
                                           "--prior", FIXTURE_PRIOR, "--output",
                                           FIXTURE_REGISTER]))
            self.assertEqual(2, gate.main(["--root", str(self.root), "--check", "--staged"]))
            self.assertEqual(2, gate.main(["--root", str(self.root), "--write",
                                           "--date", "2026-02-03"]))
        self.assertIn("--staged and --tree are alternatives", stdout.getvalue())
        self.assertIn("--write needs --revision", stdout.getvalue())

    def test_cli_publishes_a_tree_bound_register_end_to_end(self):
        self.seed()
        (self.root / "edited.py").write_text("value = 42\n", encoding="utf-8")
        git(self.root, "add", "-A")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(0, gate.main(["--root", str(self.root), "--write", "--staged",
                                           "--date", "2026-02-03", "--replace-existing",
                                           "--prior", FIXTURE_PRIOR, "--output",
                                           FIXTURE_REGISTER]))
        self.assertIn('"binding":"TREE"', out.getvalue())
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "one commit through the cli")
        with contextlib.redirect_stdout(out):
            self.assertEqual(0, gate.main(["--root", str(self.root), "--check",
                                           "--output", FIXTURE_REGISTER]))
        self.assertIn('"findings": []', out.getvalue())


if __name__ == "__main__":
    unittest.main()
