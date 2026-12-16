#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Validate the selected native runtime campaign's recorded outputs, not product acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re

QUANTUM = 50_000_000
PLATFORMS = {'qemu_cortex_m3': 'qemu_cortex_m3/ti_lm3s6965',
             'qemu_riscv32': 'qemu_riscv32/qemu_virt_riscv32'}
BOARDS = tuple(PLATFORMS)
SUITE = 'zarc.runtime.native_application'
REVISION = re.compile(r'[0-9a-f]{40}')
# Firmware failure markers place FAIL inside the marker (ZARC-SIL CODEC FAIL), so a
# line prefix cannot be the only test for one.
FAIL_TOKEN = re.compile(r'(?<![A-Za-z0-9])FAIL(?![A-Za-z0-9])')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path, limit=8 * 1024 * 1024):
    require(path.is_file() and not path.is_symlink(), f'missing regular artifact: {path}')
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, f'oversized artifact: {path}')
    return data.decode('utf-8', errors='strict')


def digest(path):
    require(path.is_file() and not path.is_symlink(), f'missing regular artifact: {path}')
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def clock_grants(log):
    lines = [line for line in log.splitlines() if line.startswith('ZARC-RUNTIME-')]
    expected = [f'ZARC-RUNTIME-GRANT {i} {i*QUANTUM} {(i+1)*QUANTUM}' for i in range(10)]
    require(lines == expected + ['ZARC-RUNTIME-LOCKSTEP PASS'], 'wrong clock grant inventory or order')
    return {'grants': 10, 'last_ns': 10 * QUANTUM}


def combined_grants(log):
    lines = [line for line in log.splitlines() if line.startswith('ZARC-COMBINED')]
    require(len(lines) == 2 and lines[1] == 'ZARC-COMBINED PASS', 'wrong combined inventory')
    match = re.fullmatch(r'ZARC-COMBINED ([0-9]{1,10}) ([0-9]{1,10}) ([0-9]{1,10}) ([0-9]{1,10})', lines[0])
    require(match is not None, 'invalid combined grant record')
    captured, request, relay, response = map(int, match.groups())
    require(request % QUANTUM == 0 and request <= captured <= request + QUANTUM and
            relay == request + 2 * QUANTUM and response == relay + 2 * QUANTUM and
            response <= 16 * QUANTUM, 'invalid combined grant relationship')
    return {'captured_ns': captured, 'request_ns': request, 'relay_ns': relay, 'response_ns': response}


def uart_markers(log, required, fail_prefix):
    lines = log.splitlines()
    family = fail_prefix.rsplit(' FAIL', 1)[0]
    require(not any(line.startswith(family) and FAIL_TOKEN.search(line) for line in lines),
            'native firmware failure marker')
    require(all(lines.count(marker) == 1 for marker in required), 'missing or repeated native firmware marker')


def twister_report(report, board):
    rows = report['testsuites']
    require(isinstance(rows, list) and len(rows) == 1, 'expected one native application suite')
    row = rows[0]
    require(row['name'] == SUITE and row['platform'] == PLATFORMS[board] and row['status'] == 'passed' and
            row.get('runnable') is True and bool(row.get('run_id')), 'native application suite not executed successfully')
    cases = row['testcases']
    require(len(cases) == 1 and cases[0]['status'] == 'passed' and
            cases[0]['identifier'] == SUITE, 'native application console testcase not passed')
    return cases[0]['identifier']


def verify(root, expected_commit):
    require(REVISION.fullmatch(expected_commit) is not None, 'invalid source revision')
    evidence = root / 'build/runtime-native-evidence'
    require(read(evidence / 'source-commit.txt').strip() == expected_commit, 'wrong recorded source revision')
    clock = root / 'build/runtime-lockstep-evidence'
    combined = root / 'build/runtime-combined-evidence'
    result = {'source_commit': expected_commit, 'scope': 'selected native runtime campaign',
              'clock': clock_grants(read(clock / 'grants.txt')),
              'combined': combined_grants(read(combined / 'grants.txt')),
              'qemu_time_domain': 'logical guest, not emulator hardware clock',
              'acceptance': 'NOT RUN', 'full_completion': False}
    uart_markers(read(clock / 'native.uart'), ('ZARC-SIL BOOT', 'ZARC-SIL CODEC ROUNDTRIP OK',
                'ZARC-SIL TRUNCATED REJECTED', 'ZARC-SIL WAKE 3', 'ZARC-SIL SMOKE DONE'), 'ZARC-SIL FAIL')
    uart_markers(read(combined / 'native.uart'), ('ZARC-SILKIT ECHO MATCHED',), 'ZARC-SILKIT FAIL')
    require(read(evidence / 'qemu-target.status').strip() == 'EXIT 0', 'native QEMU target did not complete successfully')
    files = [clock / 'grants.txt', clock / 'native.uart', combined / 'grants.txt', combined / 'native.uart',
             evidence / 'qemu-target.log', evidence / 'qemu-target.status', evidence / 'source-commit.txt',
             evidence / 'inputs.sha256', evidence / 'tool-versions.txt']
    result['native_app'] = {}
    for board in BOARDS:
        job = evidence / ('native-app-' + board)
        report = job / 'twister.json'
        result['native_app'][board] = twister_report(json.loads(read(report)), board)
        files.append(report)
        config = job / 'kernel.config'
        retained_digest = digest(config)
        original = list(job.rglob('.config'))
        require(not original or (len(original) == 1 and digest(original[0]) == retained_digest),
                'ambiguous or changed original kernel config')
        files.append(config)
        for pattern in ('zephyr.elf', 'handler.log'):
            matches = list(job.rglob(pattern))
            require(len(matches) == 1, 'missing or ambiguous native application artifact: ' + pattern)
            files.extend(matches)
        uart_markers(read(matches[0]), ('ZARC-NATIVE-APP PASS',), 'ZARC-NATIVE-APP FAIL')
    result['artifacts_sha256'] = {str(p.relative_to(root)): digest(p) for p in files}
    result['selected_native_campaign'] = 'PASS'
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_root', type=Path)
    parser.add_argument('source_commit')
    args = parser.parse_args()
    root = args.source_root.resolve(strict=True)
    result = verify(root, args.source_commit)
    output = root / 'build/runtime-native-evidence/summary.json'
    with output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print('Selected native runtime campaign PASS; full completion and acceptance not established.')
