"""Build the initial canonical register from its retained ZIP, without claiming work."""
import argparse
import csv
import io
import os
import tempfile
import zipfile
from pathlib import Path

FIELDS = (
    'Owner', 'Claim Token', 'Claim Time', 'Last Updated', 'Requirement IDs',
    'Files', 'Branch', 'Commit', 'Pull Request', 'CI Status', 'Tests Executed',
    'Evidence', 'Blocker', 'Next Action', 'Merge Commit', 'Completed Time',
    'Remaining Limitations', 'Snapshot Status', 'Snapshot Priority',
)
PRIORITIES = {'Highest': 'P0', 'High': 'P1', 'Medium': 'P2', 'P0/P1': 'P0',
              'P1/P2': 'P1', 'P0/P2': 'P0', 'P2/P3': 'P2'}
STATUSES = {'To Do': 'TO DO', 'In Review': 'IN REVIEW',
            'In Progress': 'BLOCKED', 'Blocked': 'BLOCKED'}
REQUIRED = {'Issue ID', 'Parent', 'Issue Type', 'Register Key', 'Repository',
            'Summary', 'Priority', 'Status', 'Source Status', 'Source Revision',
            'Acceptance Criteria', 'Description', 'Dependencies'}


def build(snapshot, expected_count=9898):
    with zipfile.ZipFile(snapshot) as archive:
        members = archive.infolist()
        if len(members) != 1 or members[0].is_dir() or not members[0].filename.endswith('.csv'):
            raise ValueError('Expected exactly one CSV member')
        if members[0].file_size > 32_000_000:
            raise ValueError('Unexpected CSV size')
        raw = archive.read(members[0])  # zipfile verifies CRC when reading.
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''), strict=True)
    headers = reader.fieldnames or []
    if len(set(headers)) != len(headers) or not REQUIRED <= set(headers) or set(FIELDS) & set(headers):
        raise ValueError('Unexpected snapshot schema')
    rows = list(reader)
    if len(rows) != expected_count or any(None in r or None in r.values() for r in rows):
        raise ValueError('Unexpected record count or row width')
    keys = [r['Register Key'] for r in rows]
    ids = [r['Issue ID'] for r in rows]
    if not all(keys) or not all(ids) or len(set(keys)) != len(keys) or len(set(ids)) != len(ids):
        raise ValueError('Empty or duplicate record identity')
    known = set(keys) | set(ids)
    for r in rows:
        if r['Parent'] and (r['Parent'] not in known or r['Parent'] in (r['Register Key'], r['Issue ID'])):
            raise ValueError('Unresolved or self parent: ' + r['Register Key'])
        old_status, old_priority = r['Status'], r['Priority']
        if old_status not in STATUSES or old_priority not in PRIORITIES:
            raise ValueError('Unmapped snapshot status or priority: ' + r['Register Key'])
        r.update(dict.fromkeys(FIELDS, ''))
        r['Snapshot Status'], r['Snapshot Priority'] = old_status, old_priority
        r['Status'], r['Priority'] = STATUSES[old_status], PRIORITIES[old_priority]
        if old_status == 'In Progress':
            r['Blocker'] = 'Historical in-progress state; live ownership and work require reconciliation.'
            r['Next Action'] = 'Check existing branches, commits and PRs before any claim or reassignment.'
        elif old_status in ('Blocked', 'In Review'):
            r['Next Action'] = 'Reconcile historical state with current source, evidence and ownership.'
        else:
            r['Next Action'] = 'Validate dependencies and current ownership before selection.'
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=headers + list(FIELDS), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def publish_new(output, content):
    # Exclusive publication: refuse to overwrite any existing canonical register.
    output = Path(output)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='', dir=output.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    publish_new(args.output, build(args.snapshot))


if __name__ == '__main__':
    main()
