import tempfile
import unittest
from pathlib import Path

from engineering.tooling.governance.bootstrap_master_task_register import ADDED_COLUMNS, SOURCE_COLUMNS
from engineering.tooling.governance.update_master_task_register import candidate, digest, read_register, serialize, update_local

COLUMNS = SOURCE_COLUMNS + ADDED_COLUMNS
NOW = "2026-12-16T01:00:00+00:00"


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


if __name__ == "__main__":
    unittest.main()
