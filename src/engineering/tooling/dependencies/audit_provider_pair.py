# SPDX-License-Identifier: Apache-2.0
"""PL-002 candidate audit of compiler-reported transitive dependencies."""
from hashlib import sha256
from pathlib import Path
import re


def digest(path):
    with path.open('rb') as stream:
        h = sha256()
        for block in iter(lambda: stream.read(65536), b''):
            h.update(block)
    return h.hexdigest()


def dependencies(raw):
    """Selected GCC/Clang -M depfile, one rule, no phony targets."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 1024 * 1024:
        raise ValueError('invalid dependency evidence size')
    text = raw.decode('utf-8').replace('\\\r\n', ' ').replace('\\\n', ' ')
    # Deliberately refuse ambiguous Make syntax instead of silently omitting paths.
    if any(c in text for c in ('\\', '$', '#', '\x00')) or text.count(':') != 1:
        raise ValueError('unsupported dependency syntax')
    target, inputs = text.split(':')
    if len(target.split()) != 1 or len(inputs.splitlines()) != 1:
        raise ValueError('one dependency rule required')
    paths = inputs.split()
    if not 1 <= len(paths) <= 8192:
        raise ValueError('invalid dependency inventory')
    return paths


def _within(path, root):
    return path == root or root in path.parents


def audit_build(*, repo, profile, kind, units, generic_roots, system_roots):
    """Audit actual dependency records; roots and selected units are owner inputs."""
    repo = Path(repo).resolve(strict=True)
    if kind not in ('PHYSICAL', 'SIMULATED', 'HOST') or not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', profile):
        raise ValueError('invalid build identity')
    if not isinstance(units, dict) or not 1 <= len(units) <= 256:
        raise ValueError('invalid selected unit inventory')
    generic = tuple((repo / p).resolve(strict=True) for p in generic_roots)
    system = tuple(Path(p).resolve(strict=True) for p in system_roots)
    if not generic or any(not p.is_dir() or p == repo or not _within(p, repo) for p in generic):
        raise ValueError('generic roots must be narrow repository subdirectories')
    if any(not p.is_dir() or _within(p, repo) or _within(repo, p) for p in system):
        raise ValueError('system roots may not overlap the repository')
    rows = []
    source_hashes = {}
    for name, spec in sorted(units.items()):
        source = (repo / name).resolve(strict=True)
        if source.relative_to(repo).as_posix() != name or not any(_within(source, p) for p in generic):
            raise ValueError('invalid generic source')
        directory = Path(spec['directory']).resolve(strict=True)
        with Path(spec['depfile']).open('rb') as stream:
            raw = stream.read(1024 * 1024 + 1)
        paths = {(directory / p).resolve(strict=True) for p in dependencies(raw)}
        if source not in paths or not all(p.is_file() for p in paths):
            raise ValueError('incomplete or invalid dependency record')
        denied = []
        for path in sorted(paths):
            if any(_within(path, root) for root in generic):
                source_hashes[path.relative_to(repo).as_posix()] = digest(path)
            elif not any(_within(path, root) for root in system):
                denied.append(str(path))
        rows.append({'source': name, 'depfile_sha256': sha256(raw).hexdigest(),
                     'dependency_count': len(paths), 'denied': denied})
    return {'profile': profile, 'kind': kind, 'units': rows, 'generic_sha256': source_hashes,
            'gate': 'HOLD' if any(r['denied'] for r in rows) else 'PASS',
            'acceptance': 'NOT RUN'}


def compare_pair(left, right):
    """Compare distinct selected provider builds without hiding either verdict."""
    if left['profile'] == right['profile']:
        raise ValueError('distinct provider identities required')
    same_units = [r['source'] for r in left['units']] == [r['source'] for r in right['units']]
    same_generic = left['generic_sha256'] == right['generic_sha256']
    passed = same_units and same_generic and left['gate'] == right['gate'] == 'PASS'
    return {'requirement': 'ZARC-PL-002', 'builds': [left, right], 'same_units': same_units,
            'same_generic_bytes': same_generic, 'gate': 'PASS' if passed else 'HOLD',
            'reproducible_builds': 'NOT RUN', 'provider_substitution': 'NOT RUN',
            'acceptance': 'NOT RUN'}
