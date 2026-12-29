"""Revision-bound Python branch coverage evidence, not acceptance."""
# SPDX-License-Identifier: Apache-2.0
from engineering.tooling.verification.structural_coverage_gate import digest, evaluate, fields, pin, require, text


def branch_arcs(value):
    """Normalize coverage.py branch arcs, including negative exit targets."""
    require(type(value) is list and all(
        type(arc) is list and len(arc) == 2 and
        all(type(n) is int for n in arc) and arc[0] > 0 and arc[1] != 0
        for arc in value), 'invalid branch inventory')
    result = {tuple(arc) for arc in value}
    require(len(result) == len(value), 'duplicate branch inventory')
    return result


def evaluate_branches(plan, execution, coverage, *, expected_plan_sha256, expected_source_commit):
    """Evaluate a pinned statement and branch plan for selected branching files.

    The branch `minimum_basis_points` floor is evaluated against every branch the
    measurement reports (`executed | missing`), so a reviewed arc exclusion never
    lowers the denominator the floor is judged on; `measurable_branches` and
    `actual_basis_points` report the waiver-adjusted figures and an unreviewed
    deficit is a separate hold.
    Rows report 'coverage_verdict' for the measured branch scope of that file only.
    It is not a requirement verdict and does not clear a report-level hold such as
    UNIT_EXECUTION_NOT_PASSED recorded in 'holds' and 'development_verdict'.
    """
    fields(plan, 'schema statement_plan branch_files')
    require(plan['schema'] == 'zarc.branch-coverage-plan/1'
            and pin(expected_plan_sha256) and digest(plan) == expected_plan_sha256,
            'branch plan identity mismatch')
    statement = evaluate(plan['statement_plan'], execution, coverage,
                         expected_plan_sha256=digest(plan['statement_plan']),
                         expected_source_commit=expected_source_commit)
    require(type(plan['branch_files']) is dict and bool(plan['branch_files'])
            and set(plan['branch_files']) <= set(plan['statement_plan']['files']),
            'invalid branch coverage scope')
    require(type(coverage.get('meta')) is dict
            and coverage['meta'].get('branch_coverage') is True,
            'branch measurement not enabled')
    rows = []
    holds = list(statement['holds'])
    for path, policy in sorted(plan['branch_files'].items()):
        fields(policy, 'minimum_basis_points exclusions')
        threshold = policy['minimum_basis_points']
        require(type(threshold) is int and 0 <= threshold <= 10000
                and type(policy['exclusions']) is list, 'invalid branch policy')
        reviewed = set()
        for exclusion in policy['exclusions']:
            fields(exclusion, 'arc rationale reviewer review_sha256')
            arc = next(iter(branch_arcs([exclusion['arc']])))
            require(arc not in reviewed and text(exclusion['rationale'])
                    and text(exclusion['reviewer']) and pin(exclusion['review_sha256']),
                    'invalid reviewed branch exclusion')
            reviewed.add(arc)
        observed = coverage['files'].get(path)
        if observed is None or 'executed_branches' not in observed or 'missing_branches' not in observed:
            holds.append(path + ':BRANCH_COVERAGE_MISSING')
            rows.append({'path': path, 'coverage_verdict': 'BLOCKED',
                         'reasons': ['BRANCH_COVERAGE_MISSING']})
            continue
        executed = branch_arcs(observed['executed_branches'])
        missing = branch_arcs(observed['missing_branches'])
        require(not executed & missing, 'overlapping branch inventory')
        require(reviewed <= missing, 'review refers to non-deficit branch')
        summary = observed.get('summary')
        expected = {'num_branches': len(executed | missing),
                    'covered_branches': len(executed), 'missing_branches': len(missing)}
        require(type(summary) is dict and all(type(summary.get(k)) is int
                and summary[k] == v for k, v in expected.items()), 'branch summary mismatch')
        scope = len(executed | missing)
        denominator = scope - len(reviewed)
        unresolved = missing - reviewed
        reasons = []
        if not denominator:
            reasons.append('EMPTY_MEASURABLE_BRANCH_SCOPE')
        elif len(executed) * 10000 < scope * threshold:
            reasons.append('BRANCH_COVERAGE_BELOW_THRESHOLD')
        if unresolved:
            reasons.append('UNREVIEWED_BRANCH_DEFICITS')
        holds.extend(path + ':' + reason for reason in reasons)
        rows.append({'path': path, 'covered_branches': len(executed),
                     'measured_branches': scope,
                     'measurable_branches': denominator, 'minimum_basis_points': threshold,
                     'actual_basis_points': len(executed) * 10000 // denominator if denominator else None,
                     'unreviewed_branches': [list(arc) for arc in sorted(unresolved)],
                     'reviewed_exclusions': policy['exclusions'],
                     'coverage_verdict': 'BLOCKED' if reasons else 'COVERAGE_MET',
                     'reasons': reasons})
    return {'schema': 'zarc.branch-coverage-review/1', 'requirement_id': 'ZARC-VER-012',
            'source_commit': expected_source_commit, 'plan_sha256': expected_plan_sha256,
            'statement_review': statement, 'branch_rows': rows, 'holds': holds,
            'development_verdict': 'BLOCKED' if holds else 'PASS',
            'review_authenticity': 'NOT VERIFIED', 'acceptance': 'NOT RUN'}
