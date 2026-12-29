import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engineering.tooling.governance import reconcile_master_task_register as reconcile
from engineering.tooling.governance.bootstrap_master_task_register import ADDED_COLUMNS, SOURCE_COLUMNS
from engineering.tooling.governance.update_master_task_register import candidate, digest, read_register, serialize, update_local

COLUMNS = SOURCE_COLUMNS + ADDED_COLUMNS
NOW = "2026-12-16T01:00:00+00:00"
STUDIO_SHA = "592af34e0f4d3b0f6f1e3f0e6f0a9d4c2b8e5a11"


def fixture(*overrides):
    rows = []
    for i, changes in enumerate(overrides, 1):
        row = dict.fromkeys(COLUMNS, "")
        row.update({"Issue ID": str(i), "Register Key": f"TASK-{i}", "Issue Type": "Task",
                    "Status": "TO DO", "Priority": "P0"})
        row.update(changes)
        rows.append(row)
    return serialize(COLUMNS, rows)


def claim(payload, **overrides):
    args = dict(expected_digest=digest(payload), key="TASK-1", owner="worker-a", token="unique-a",
                timestamp=NOW, action="claim", next_action="Inspect source", revision="abc123", branch="impl/TASK-1")
    args.update(overrides)
    return candidate(payload, **args)


class UpdateTests(unittest.TestCase):
    def test_claim_changes_only_selected_record(self):
        original = fixture({"Source Revision": "historical-sha"}, {"Description": 'preserve, "quoted"\ntext'})
        output = claim(original)
        _, before = read_register(original)
        _, after = read_register(output)
        self.assertEqual(after[1], before[1])
        self.assertEqual(after[0]["Status"], "CLAIMED")
        self.assertEqual(after[0]["Owner"], "worker-a")
        self.assertEqual(after[0]["Claim Token"], "unique-a")
        self.assertEqual(after[0]["Claim Time"], NOW)
        self.assertEqual(after[0]["Source Revision"], "historical-sha")
        self.assertEqual(after[0]["Starting Revision"], "abc123")

    def test_stale_digest_and_double_claim_rejected(self):
        original = fixture({})
        claimed = claim(original)
        with self.assertRaisesRegex(ValueError, "stale"):
            claim(claimed, expected_digest=digest(original))
        with self.assertRaisesRegex(ValueError, "already owned"):
            claim(claimed, owner="worker-b", token="unique-b")

    def test_duplicate_token_rejected(self):
        original = fixture({}, {"Status": "CLAIMED", "Claim Token": "unique-a"})
        with self.assertRaisesRegex(ValueError, "already used"):
            claim(original)

    def test_dependency_must_be_done(self):
        for state in ("TO DO", "BLOCKED", "MERGED", "NOT APPLICABLE"):
            with self.subTest(state=state), self.assertRaisesRegex(ValueError, "unresolved dependency"):
                claim(fixture({"Dependencies": "TASK-2"}, {"Status": state}))
        claim(fixture({"Dependencies": "TASK-2"}, {"Status": "DONE"}))

    def test_parent_and_epic_rejected(self):
        for original in (fixture({"Issue Type": "Epic"}), fixture({}, {"Parent": "1"})):
            with self.assertRaisesRegex(ValueError, "parent or epic"):
                claim(original)

    def test_blocked_task_and_missing_start_identity_rejected(self):
        with self.assertRaisesRegex(ValueError, "not available"):
            claim(fixture({"Status": "BLOCKED"}))
        with self.assertRaisesRegex(ValueError, "starting revision"):
            claim(fixture({}), revision="")

    def test_only_owner_can_update_and_terminal_status_is_rejected(self):
        claimed = claim(fixture({}))
        args = dict(expected_digest=digest(claimed), key="TASK-1", owner="worker-a", token="unique-a",
                    timestamp=NOW, action="update", next_action="Read source", status="ANALYZING")
        result = candidate(claimed, **args)
        self.assertEqual(read_register(result)[1][0]["Status"], "ANALYZING")
        for change, pattern in (({"token": "other"}, "ownership mismatch"), ({"status": "DONE"}, "unsupported transition"),
                                ({"updates": {"Register Key": "changed"}}, "unsupported update fields"),
                                ({"status": "BLOCKED"}, "explicit blocker")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, pattern):
                candidate(claimed, **(args | change))

    def test_local_lock_and_compare_and_swap(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "master-task-register.csv"
            original = fixture({})
            path.write_bytes(original)
            args = dict(expected_digest=digest(original), key="TASK-1", owner="worker-a", token="unique-a",
                        timestamp=NOW, action="claim", next_action="Inspect", revision="abc", branch="impl/TASK-1")
            lock = path.with_name(path.name + ".update-lock")
            lock.write_text("existing writer")
            with self.assertRaises(FileExistsError):
                update_local(path, **args)
            self.assertEqual(path.read_bytes(), original)
            lock.unlink()
            result = update_local(path, **args)
            self.assertEqual(result, digest(path.read_bytes()))
            with self.assertRaisesRegex(ValueError, "stale"):
                update_local(path, **args)
            self.assertFalse(lock.exists())


def task_row(**overrides):
    row = dict.fromkeys(COLUMNS, "")
    row.update({"Issue ID": "1", "Register Key": "TASK-1", "Issue Type": "Task", "Status": "TO DO",
                "Priority": "P0", "Repository": "ZARC-Studio", "Summary": "Link the recorded run",
                "Source Reference": "requirements/tasks.json", "Source ID": "STU-T-1"})
    row.update(overrides)
    return row


class FakeRepo:
    """RepoCtx stand-in: a revision anchor plus the blob map of one synthetic main."""

    def __init__(self, name, path, blobs):
        self.name, self.path, self.sha = name, path, STUDIO_SHA
        self.blobs = {blob: "0" * 40 for blob in blobs}

    def exists(self, path):
        return path in self.blobs

    def blob(self, path):
        return self.blobs.get(path)


class EvidencePromotionTests(unittest.TestCase):
    """Programme A reconciliation: a TESTED task is REALIZED only while its evidence resolves.

    The generator classifies rows into the five published classes (REALIZED, STALE-SOURCE, OPEN,
    BLOCKED-CONFIRMED, BLOCKED-UNCONFIRMED, see docs/governance/master-task-register-reconciliation-2026-12-16.json
    method.classification_rule). Both limbs of the expected-evidence check used to record REALIZED, so a
    row whose recorded evidence files were absent at Studio main was reported as realized work and the
    refusal survived only as prose. These cases pin the refusal: missing evidence classifies, and the
    present-evidence case still promotes so the assertion cannot be satisfied by a dead classifier.
    """

    def reconcile(self, expected_evidence, main_blobs):
        """Reconcile one Studio tasks.json row against a synthetic main; return (rows, analysis)."""
        task = {"id": "STU-T-1", "status": "TESTED", "tests": ["tests/test_recorded_run.py"]}
        if expected_evidence is not None:
            task["expected_evidence"] = expected_evidence
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkout = {name: root / name for name in ("ZARC", "ZARC-Studio", "OAIF")}
            for path in checkout.values():
                (path / "requirements").mkdir(parents=True)
            (checkout["ZARC-Studio"] / "requirements" / "tasks.json").write_text(
                json.dumps({"tasks": [task]}), encoding="utf-8")
            register = root / "master-task-register.csv"
            register.write_bytes(serialize(COLUMNS, [task_row()]))
            build = root / "build"
            output = root / "candidate.csv"
            paths = {name: str(path) for name, path in checkout.items()}
            fakes = {"ZARC": FakeRepo("ZARC", paths["ZARC"], []),
                     "ZARC-Studio": FakeRepo("ZARC-Studio", paths["ZARC-Studio"], main_blobs),
                     "OAIF": FakeRepo("OAIF", paths["OAIF"], [])}
            arguments = (("REPOS", paths), ("REGISTER", str(register)), ("BUILD", str(build)),
                         ("GH_CACHE", str(build / "gh-cache.json")), ("ANALYSIS", str(build / "recon-analysis.json")),
                         ("RepoCtx", lambda name: fakes[name]),
                         ("build_gh_cache", lambda issues, runs: {"issues": {}, "runs": {}}))
            with contextlib.ExitStack() as stack:
                for attribute, value in arguments:
                    stack.enter_context(mock.patch.object(reconcile, attribute, value))
                stack.enter_context(mock.patch.object(sys, "argv", ["reconcile", "--output", str(output)]))
                stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                self.assertEqual(reconcile.main(), 0)
            rows = read_register(output.read_bytes())[1]
            analysis = json.loads((build / "recon-analysis.json").read_text(encoding="utf-8"))
        return rows, analysis

    def test_absent_evidence_is_stale_source_not_realized(self):
        rows, analysis = self.reconcile("['evidence/runs/campaign.log']", [])
        self.assertEqual(analysis["class_counts"], {"STALE-SOURCE": 1})
        self.assertNotIn("REALIZED", analysis["class_counts"])
        self.assertEqual(analysis["per_repo_class_counts"]["ZARC-Studio"], {"STALE-SOURCE": 1})
        self.assertEqual(rows[0]["Status"], "TO DO")
        self.assertIn("evidence/runs/campaign.log", rows[0]["Next Action"])
        self.assertIn("expected evidence missing at current main", rows[0]["Remaining Limitations"])
        self.assertEqual(analysis["unresolved"][0]["issue_id"], "1")
        self.assertIn("evidence/runs/campaign.log", analysis["unresolved"][0]["reason"])
        self.assertNotIn("REALIZED", analysis["spot_samples"])

    def test_partially_absent_evidence_is_stale_source_not_realized(self):
        rows, analysis = self.reconcile("['evidence/runs/a.log', 'evidence/runs/b.log']", ["evidence/runs/a.log"])
        self.assertEqual(analysis["class_counts"], {"STALE-SOURCE": 1})
        self.assertNotIn("REALIZED", analysis["class_counts"])
        self.assertIn("evidence/runs/b.log", rows[0]["Next Action"])

    def test_no_recorded_evidence_path_is_open_not_realized(self):
        rows, analysis = self.reconcile(None, [])
        self.assertEqual(analysis["class_counts"], {"OPEN": 1})
        self.assertNotIn("REALIZED", analysis["class_counts"])
        self.assertEqual(rows[0]["Status"], "TO DO")
        self.assertIn("(none recorded)", rows[0]["Next Action"])
        self.assertIn("(none recorded)", analysis["unresolved"][0]["reason"])

    def test_present_evidence_still_promotes(self):
        present = ["evidence/runs/campaign.log"]
        rows, analysis = self.reconcile("['evidence/runs/campaign.log']", present)
        self.assertEqual(analysis["class_counts"], {"REALIZED": 1})
        self.assertEqual(analysis["per_repo_class_counts"]["ZARC-Studio"], {"REALIZED": 1})
        self.assertIn("expected evidence present: evidence/runs/campaign.log", rows[0]["Evidence"])
        self.assertEqual(analysis["unresolved"], [])


if __name__ == "__main__":
    unittest.main()
