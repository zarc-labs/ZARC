"""Compare retained outputs of two component implementations (R3-SU-02)."""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
import json
import re


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pin(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def text(value):
    return type(value) is str and 0 < len(value) <= 512 and bool(value.strip())


def fields(value, names):
    require(type(value) is dict and set(value) == set(names.split()), 'invalid record fields')


def identifiers(value):
    return (type(value) is list and len(value) <= 1024 and all(text(x) for x in value)
            and len(value) == len(set(value)))


def compare(contract, plan, baseline, replacement, outputs, *, expected_plan_sha256):
    """Reconcile actual retained output bytes and declared cost/reverification.

    This bounded exact-output comparison does not authenticate independent
    measurements, integrator identities or admission authority.
    """
    fields(plan, 'schema contract_sha256 scope_sha256 input_sha256 cases reverification')
    require(plan['schema'] == 'zarc.substitution-plan/1' and pin(expected_plan_sha256)
            and digest(plan) == expected_plan_sha256 and type(contract) is bytes
            and 0 < len(contract) <= 1024 * 1024
            and sha256(contract).hexdigest() == plan['contract_sha256']
            and all(pin(plan[k]) for k in ('scope_sha256', 'input_sha256'))
            and identifiers(plan['cases']) and bool(plan['cases'])
            and identifiers(plan['reverification']) and bool(plan['reverification']), 'invalid pinned plan')
    require(type(outputs) is dict and set(outputs) == {'baseline', 'replacement'}, 'invalid output inventory')
    holds = []
    for role, record in (('baseline', baseline), ('replacement', replacement)):
        fields(record, 'component version artifact_sha256 contract_sha256 scope_sha256 input_sha256 cost_cents cases reverification unsupported_semantics residual_dependencies')
        require(text(record['component']) and text(record['version']) and pin(record['artifact_sha256'])
                and type(record['cost_cents']) is int and 0 <= record['cost_cents'] <= 10**12
                and identifiers(record['unsupported_semantics']) and identifiers(record['residual_dependencies'])
                and all(pin(record[k]) for k in ('contract_sha256', 'scope_sha256', 'input_sha256')),
                'invalid component record')
        for k in ('contract_sha256', 'scope_sha256', 'input_sha256'):
            if record[k] != plan[k]:
                holds.append(role + ':' + k.upper() + '_MISMATCH')
        for k, expected in (('cases', plan['cases']), ('reverification', plan['reverification'])):
            require(type(record[k]) is dict and set(record[k]) <= set(expected)
                    and all(pin(v) for v in record[k].values()), 'invalid case or evidence inventory')
        require(type(outputs[role]) is dict and set(outputs[role]) == set(record['cases']), 'output inventory mismatch')
        for k, value in outputs[role].items():
            require(type(value) is bytes and len(value) <= 1024 * 1024
                    and sha256(value).hexdigest() == record['cases'][k], 'output digest mismatch')
        if set(record['reverification']) != set(plan['reverification']):
            holds.append(role + ':REVERIFICATION_EVIDENCE_MISSING')
        if record['unsupported_semantics']:
            holds.append(role + ':UNSUPPORTED_SEMANTICS')
    if baseline['artifact_sha256'] == replacement['artifact_sha256']:
        holds.append('DISTINCT_IMPLEMENTATION_NOT_ESTABLISHED')
    rows = []
    for case in plan['cases']:
        a, b = (outputs[role].get(case) for role in ('baseline', 'replacement'))
        state = 'MISSING' if a is None or b is None else 'MATCH' if a == b else 'DIFFERENT'
        if state != 'MATCH':
            holds.append(case + ':' + state)
        rows.append({'case': case, 'comparison': state, 'baseline_sha256': baseline['cases'].get(case),
                     'replacement_sha256': replacement['cases'].get(case)})
    return {'schema': 'zarc.substitution-comparison/1', 'plan_sha256': expected_plan_sha256,
            'baseline_sha256': digest(baseline), 'replacement_sha256': digest(replacement),
            'cases': rows, 'cost_difference_cents': replacement['cost_cents'] - baseline['cost_cents'],
            'required_reverification': list(plan['reverification']),
            'residual_dependencies': {role: list(record['residual_dependencies']) for role, record in
                                      (('baseline', baseline), ('replacement', replacement))},
            'holds': holds, 'development_verdict': 'HOLD' if holds else 'MATCHED OUTPUTS',
            'evidence_authenticity': 'NOT VERIFIED', 'acceptance': 'NOT RUN'}
