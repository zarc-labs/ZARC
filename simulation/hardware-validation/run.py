#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run selected native hardware fixtures; never equate a subset with completion."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess

ZEPHYR = '413b789deb391d3a37d06b463288a5fe765ee57e'


def verify_report(report, board, suite, cases):
    rows = report['testsuites']
    if len(rows) != 1:
        raise ValueError('expected exactly one executed suite')
    row = rows[0]
    if (row['name'] != suite or row['platform'] != board or row['status'] != 'passed'
            or row.get('runnable') is not True or not row.get('run_id')):
        raise ValueError('missing or nonpassing native suite')
    found = row['testcases']
    if not found or any(c['status'] != 'passed' for c in found):
        raise ValueError('missing or nonpassing testcase')
    names = [c['identifier'].rsplit('.', 1)[-1].removeprefix('test_') for c in found]
    if cases and sorted(names) != sorted(cases):
        raise ValueError('wrong testcase inventory')
    if not cases and len(names) != 1:
        raise ValueError('wrong console harness inventory')
    return [c['identifier'] for c in found]


def git(path, *args):
    return subprocess.check_output(['git', '-C', str(path), *args], text=True).strip()


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def execute(command, cwd, log, timeout):
    with log.open('xb') as f:
        proc = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            return proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            raise


def run(root, workspace, out):
    if root == out or root in out.parents or workspace == out or workspace in out.parents:
        raise ValueError('output must be outside source and toolchain workspace')
    zephyr = workspace / 'zephyr'
    if git(root, 'status', '--porcelain') or git(zephyr, 'status', '--porcelain'):
        raise ValueError('source and Zephyr must be clean')
    if git(zephyr, 'rev-parse', 'HEAD') != ZEPHYR:
        raise ValueError('wrong Zephyr revision')
    source = git(root, 'rev-parse', 'HEAD')
    catalog = json.loads((root / 'simulation/hardware-validation/catalog.json').read_text())
    out.mkdir(exist_ok=False)
    results = []
    for fixture in catalog['twister_fixtures']:
        for board in fixture['boards']:
            app = root / fixture['path']
            name = fixture['suite']
            job = out / (name + '-' + board)
            row = {'suite': name, 'board': board, 'status': 'NOT RUN'}
            log = out / (job.name + '.log')
            try:
                if not (app / 'testcase.yaml').is_file():
                    raise FileNotFoundError('fixture missing from integrated checkout')
                cmd = ['west', 'twister', '-T', str(app), '-p', board, '--outdir', str(job)]
                row['command'] = cmd
                code = execute(cmd, workspace, log, 1800)
                if code:
                    raise RuntimeError(f'Twister returned {code}')
                report = job / 'twister.json'
                row['cases'] = verify_report(json.loads(report.read_text()), board, name, fixture['cases'])
                artifacts = [report, log]
                for pattern in ('zephyr.exe' if board == 'native_sim' else 'zephyr.elf', '.config', 'handler.log'):
                    matched = list(job.rglob(pattern))
                    if len(matched) != 1:
                        raise ValueError('missing or ambiguous native artifact: ' + pattern)
                    artifacts.extend(matched)
                row['artifacts'] = {str(p.relative_to(out)): digest(p) for p in artifacts}
                row['status'] = 'PASS scoped'
            except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired) as exc:
                row['status'] = 'FAILED OR NOT RUN'
                row['reason'] = str(exc)
            results.append(row)
    unchanged = git(root, 'rev-parse', 'HEAD') == source and not git(root, 'status', '--porcelain')
    scoped = bool(results) and unchanged and all(r['status'] == 'PASS scoped' for r in results)
    summary = {'source': source, 'zephyr': ZEPHYR, 'source_unchanged': unchanged,
               'selected_native_fixtures_pass': scoped, 'full_virtual_completion': False,
               'remaining': catalog['remaining'], 'results': results}
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    return 2 if scoped else 1  # 2 = subset passed, full scope still open


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('west_workspace', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    raise SystemExit(run(a.source.resolve(strict=True), a.west_workspace.resolve(strict=True), a.output.resolve()))
