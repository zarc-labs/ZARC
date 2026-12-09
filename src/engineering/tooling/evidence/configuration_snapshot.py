# SPDX-License-Identifier: MIT
"""Compare controlled Git trees without changing baseline or approval records."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

SCOPES = ('docs/architecture/5.0.0', 'docs/requirements/5.0.0')
BASELINE = SCOPES[0] + '/baseline.json'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE)


def commit(root, value):
    require(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{40}', value), 'full commit SHA required')
    require(git(root, 'rev-parse', '--verify', value + '^{commit}').decode().strip() == value,
            'identity is not the selected commit')
    return value


def tree(root, revision):
    raw = git(root, 'ls-tree', '-r', '-z', revision, '--', *SCOPES)
    result = {}
    for entry in raw.split(b'\0'):
        if not entry:
            continue
        meta, name = entry.split(b'\t', 1)
        mode, kind, oid = meta.decode('ascii').split()
        path = name.decode('utf-8')
        require(path not in result, 'duplicate path')
        result[path] = {'mode': mode, 'kind': kind, 'oid': oid}
    return result


def read_blob(root, entry):
    require(entry['kind'] == 'blob' and entry['mode'] in {'100644', '100755'}, 'not a regular Git blob')
    return git(root, 'cat-file', 'blob', entry['oid'])


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def snapshot(root, revision):
    revision = commit(root, revision)
    selected = tree(root, revision)
    require(BASELINE in selected, 'architecture baseline missing')
    baseline = json.loads(read_blob(root, selected[BASELINE]), object_pairs_hook=unique_object)
    recorded = baseline['recorded_commit']
    require(isinstance(recorded, str) and re.fullmatch(r'[0-9a-f]{40}', recorded), 'invalid recorded commit')
    hashes = baseline['artifact_sha256']
    require(isinstance(hashes, dict) and hashes, 'missing controlled artifact inventory')
    checks = []
    for path, digest in sorted(hashes.items()):
        require(path.startswith(SCOPES[1] + '/') and re.fullmatch(r'[0-9a-f]{64}', digest), 'invalid artifact declaration')
        entry = selected.get(path)
        actual = None
        if entry and entry['kind'] == 'blob' and entry['mode'] in {'100644', '100755'}:
            actual = hashlib.sha256(read_blob(root, entry)).hexdigest()
        checks.append({'path': path, 'expected': digest, 'actual': actual,
                       'status': 'MATCH' if actual == digest else 'HOLD'})
    differences = None
    try:
        prior = tree(root, commit(root, recorded))
    except subprocess.CalledProcessError:
        historical_status = 'UNAVAILABLE'
    else:
        historical_status = 'AVAILABLE'
        differences = []
        for path in sorted(set(prior) | set(selected)):
            before, after = prior.get(path), selected.get(path)
            if before != after:
                differences.append({'path': path, 'before': before, 'after': after,
                                    'change': 'ADDED' if before is None else 'REMOVED' if after is None else 'CHANGED'})
    undeclared = sorted(p for p in selected if p.startswith(SCOPES[1] + '/') and p not in hashes)
    # The baseline metadata cannot identify its own Git commit. Report its
    # change separately rather than making content comparison impossible.
    metadata_changed = None if differences is None else any(d['path'] == BASELINE for d in differences)
    content_changed = any(d['path'] != BASELINE for d in differences or [])
    hold = historical_status != 'AVAILABLE' or content_changed or bool(undeclared) or any(c['status'] != 'MATCH' for c in checks)
    return {'selected_commit': revision, 'recorded_commit': recorded, 'historical_status': historical_status,
            'controlled_artifacts': checks, 'undeclared_requirements_paths': undeclared,
            'scope_differences': differences, 'baseline_metadata_changed': metadata_changed,
            'status': 'HOLD' if hold else 'CONTENT MATCH',
            'approval_verified': False, 'acceptance': 'NOT RUN'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    parser.add_argument('--revision', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = snapshot(args.repo, args.revision)
    with args.output.open('x', encoding='utf-8') as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write('\n')
    return int(result['status'] == 'HOLD')


if __name__ == '__main__':
    raise SystemExit(main())
