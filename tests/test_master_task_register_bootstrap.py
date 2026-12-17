import csv
import io
import tempfile
import unittest
from engineering.local_exchange.serialization import git_blob_sha1
import zipfile
from pathlib import Path

from engineering.tooling.governance.bootstrap_master_task_register import MEMBER, SOURCE_COLUMNS, migrate, publish_local


def fixture(*overrides, members=(MEMBER,)):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=SOURCE_COLUMNS)
    writer.writeheader()
    for i, change in enumerate(overrides, 1):
        record = dict.fromkeys(SOURCE_COLUMNS, "")
        record.update({"Issue ID": str(i), "Register Key": f"TASK-{i}", "Issue Type": "Task",
                       "Priority": "Highest", "Status": "To Do", "Source Status": "HISTORICAL"})
        record.update(change)
        writer.writerow(record)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zipped:
        for member in members:
            zipped.writestr(member, output.getvalue())
    return archive.getvalue()


def convert(archive, mapping=None, count=1, identity=None):
    blob = git_blob_sha1(archive)
    return migrate(archive, {"Highest": "P0"} if mapping is None else mapping,
                   expected_blob=blob if identity is None else identity, expected_rows=count,
                   timestamp="2026-12-16T01:00:00+00:00")


class BootstrapTests(unittest.TestCase):
    def test_preserves_source_fields_and_quarantines_unverified_ownership(self):
        archive = fixture({"Description": 'one, "two"\nthree'},
                          {"Status": "In Progress", "Parent": "1", "Dependencies": "TASK-1"})
        rows = list(csv.DictReader(io.StringIO(convert(archive, count=2).decode())))
        self.assertEqual(rows[0]["Description"], 'one, "two"\nthree')
        self.assertEqual(rows[0]["Status"], "TO DO")
        self.assertEqual(rows[1]["Status"], "BLOCKED")
        self.assertEqual(rows[1]["Initial Workflow Status"], "In Progress")
        self.assertEqual(rows[1]["Source Status"], "HISTORICAL")
        self.assertEqual(rows[1]["Owner"], "")
        self.assertEqual(rows[1]["Claim Token"], "")
        self.assertEqual(rows[1]["Priority"], "P0")
        self.assertEqual(rows[1]["Initial Priority"], "Highest")

    def test_rejects_duplicate_key(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            convert(fixture({}, {"Register Key": "TASK-1"}), count=2)

    def test_rejects_unknown_dependency(self):
        with self.assertRaisesRegex(ValueError, "dependency"):
            convert(fixture({"Dependencies": "MISSING"}))

    def test_rejects_unknown_parent(self):
        with self.assertRaisesRegex(ValueError, "parent"):
            convert(fixture({"Parent": "MISSING"}))

    def test_rejects_self_parent_and_dependency_by_key_or_id(self):
        for identity in ("1", "TASK-1"):
            with self.subTest(identity=identity):
                with self.assertRaisesRegex(ValueError, "self parent"):
                    convert(fixture({"Parent": identity}))
                with self.assertRaisesRegex(ValueError, "self dependency"):
                    convert(fixture({"Dependencies": identity}))

    def test_requires_explicit_priority_mapping(self):
        with self.assertRaisesRegex(ValueError, "mapping"):
            convert(fixture({"Priority": "P0/P1"}))
        with self.assertRaisesRegex(ValueError, "mapping"):
            convert(fixture({}), {"Highest": "High"})

    def test_rejects_unknown_workflow_status(self):
        with self.assertRaisesRegex(ValueError, "workflow status"):
            convert(fixture({"Status": "DONE"}))

    def test_rejects_wrong_blob_and_row_count(self):
        with self.assertRaisesRegex(ValueError, "identity"):
            convert(fixture({}), identity="0" * 40)
        with self.assertRaisesRegex(ValueError, "count"):
            convert(fixture({}), count=2)

    def test_rejects_extra_member(self):
        with self.assertRaisesRegex(ValueError, "exactly"):
            convert(fixture({}, members=(MEMBER, "extra.csv")))

    def test_exclusive_publication_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "master-task-register.csv"
            publish_local(target, b"original")
            with self.assertRaises(FileExistsError):
                publish_local(target, b"replacement")
            self.assertEqual(target.read_bytes(), b"original")
            self.assertEqual(list(target.parent.iterdir()), [target])


if __name__ == "__main__":
    unittest.main()
