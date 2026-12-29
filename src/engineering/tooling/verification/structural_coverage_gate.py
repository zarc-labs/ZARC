"""Reconcile scoped Python statement coverage; never grant acceptance."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import PurePosixPath
import re

from engineering.local_exchange.serialization import sha256_object


def digest(value):
    # Canonical shared encoding (sorted keys, compact separators, ensure_ascii=False,
    # allow_nan=False, UTF-8), identical to test_category_gate.digest so both gates
    # agree on the bytes they hash.
    return sha256_object(value)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pin(value, length=64):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{%d}' % length, value) is not None


def fields(value, names):
    require(type(value) is dict and set(value) == set(names.split()), 'invalid record fields')


def text(value):
    return type(value) is str and bool(value.strip())


def lines(value):
    require(type(value) is list and all(type(n) is int and n > 0 for n in value)
            and len(set(value)) == len(value), 'invalid line inventory')
    return set(value)


def evaluate(plan, execution, coverage, *, expected_plan_sha256, expected_source_commit):
    """Check a pinned plan and coverage/execution pair for the selected scope.

    This is statement coverage only. Review references are not authenticated.
    The `minimum_basis_points` floor is evaluated against the full measured scope
    (`executed | missing | excluded`), so a reviewed exclusion never lowers the
    denominator the floor is judged on; `measurable_lines` and `actual_basis_points`
    report the waiver-adjusted figures, and an unreviewed deficit is a separate hold.
    Per-file rows carry 'coverage_verdict', which describes the measured coverage
    scope for that file only; it is never a requirement verdict and does not clear
    a 'development_verdict' hold recorded for the report as a whole.
    Caller must independently establish build and artifact provenance.
    """
    fields(plan, 'schema source_commit requirements_manifest_sha256 configuration_sha256 build_sha256 assurance_level execution_sha256 coverage_sha256 files')
    require(plan['schema'] == 'zarc.statement-coverage-plan/1'
            and pin(expected_source_commit, 40) and plan['source_commit'] == expected_source_commit
            and pin(expected_plan_sha256) and digest(plan) == expected_plan_sha256
            and all(pin(plan[k]) for k in ('requirements_manifest_sha256', 'configuration_sha256',
                                          'build_sha256', 'execution_sha256', 'coverage_sha256'))
            and text(plan['assurance_level']), 'plan identity mismatch')
    require(type(execution) is dict and execution.get('schema') == 'zarc.unit-execution/1'
            and execution.get('source_commit') == expected_source_commit
            and execution.get('requirements_manifest_sha256') == plan['requirements_manifest_sha256']
            and execution.get('acceptance') == 'NOT RUN'
            and digest(execution) == plan['execution_sha256'], 'execution identity mismatch')
    require(type(coverage) is dict and digest(coverage) == plan['coverage_sha256']
            and type(coverage.get('files')) is dict, 'coverage identity mismatch')
    require(type(plan['files']) is dict and bool(plan['files']), 'empty coverage scope')
    rows = []
    holds = []
    if execution.get('development_verdict') != 'PASS':
        holds.append('UNIT_EXECUTION_NOT_PASSED')
    for path, policy in sorted(plan['files'].items()):
        require(text(path) and not PurePosixPath(path).is_absolute()
                and '..' not in PurePosixPath(path).parts and str(PurePosixPath(path)) == path
                and '\\' not in path, 'invalid source path')
        fields(policy, 'minimum_basis_points exclusions')
        threshold = policy['minimum_basis_points']
        require(type(threshold) is int and 0 <= threshold <= 10000
                and type(policy['exclusions']) is list, 'invalid coverage policy')
        reviewed = set()
        for exclusion in policy['exclusions']:
            fields(exclusion, 'line kind rationale reviewer review_sha256')
            line = exclusion['line']
            require(type(line) is int and line > 0 and line not in reviewed
                    and exclusion['kind'] in ('UNREACHABLE', 'EXCLUDED')
                    and text(exclusion['rationale']) and text(exclusion['reviewer'])
                    and pin(exclusion['review_sha256']), 'invalid reviewed exclusion')
            reviewed.add(line)
        observed = coverage['files'].get(path)
        if observed is None:
            holds.append(path + ':COVERAGE_MISSING')
            rows.append({'path': path, 'coverage_verdict': 'BLOCKED',
                         'reason': 'COVERAGE_MISSING'})
            continue
        require(type(observed) is dict, 'invalid coverage file')
        executed, missing, excluded = (lines(observed[k]) for k in ('executed_lines', 'missing_lines', 'excluded_lines'))
        require(not (executed & missing or executed & excluded or missing & excluded), 'overlapping line inventory')
        require(reviewed <= missing | excluded, 'review refers to non-deficit line')
        for item in policy['exclusions']:
            require(item['line'] in (excluded if item['kind'] == 'EXCLUDED' else missing), 'exclusion kind mismatch')
        unresolved = (missing | excluded) - reviewed
        scope = len(executed | missing | excluded)
        denominator = scope - len(reviewed)
        covered = len(executed)
        reasons = []
        if not denominator:
            reasons.append('EMPTY_MEASURABLE_SCOPE')
        elif covered * 10000 < scope * threshold:
            reasons.append('COVERAGE_BELOW_THRESHOLD')
        if unresolved:
            reasons.append('UNREVIEWED_DEFICITS')
        holds.extend(path + ':' + reason for reason in reasons)
        rows.append({'path': path, 'covered_lines': covered, 'measured_lines': scope,
                     'measurable_lines': denominator, 'minimum_basis_points': threshold, 'actual_basis_points': covered * 10000 // denominator if denominator else None,
                     'unreviewed_lines': sorted(unresolved), 'reviewed_exclusions': policy['exclusions'],
                     # Coverage-scope observation only: it is not a requirement verdict and
                     # does not clear holds recorded elsewhere in this report.
                     'coverage_verdict': 'BLOCKED' if reasons else 'COVERAGE_MET', 'reasons': reasons})
    return {'schema': 'zarc.statement-coverage-review/1', 'requirement_id': 'ZARC-VER-012',
            'source_commit': expected_source_commit, 'plan_sha256': expected_plan_sha256,
            'build_sha256': plan['build_sha256'], 'configuration_sha256': plan['configuration_sha256'],
            'assurance_level': plan['assurance_level'], 'execution_sha256': plan['execution_sha256'],
            'coverage_sha256': plan['coverage_sha256'], 'rows': rows, 'holds': holds,
            'development_verdict': 'BLOCKED' if holds else 'PASS',
            'review_authenticity': 'NOT VERIFIED', 'acceptance': 'NOT RUN'}
