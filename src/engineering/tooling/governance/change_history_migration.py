"""Bounded change-history migration with explicit loss and rollback (R3-CH-03)."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import hashlib
import json
import re


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def text(value):
    return type(value) is str and 0 < len(value) <= 512 and bool(value.strip())


def pin(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def fields(value, names):
    require(type(value) is dict and set(value) == set(names.split()), 'invalid record fields')


def migrate(history, plan, *, history_sha256, plan_sha256):
    """Produce a reversible candidate exchange; do not authorize a migration."""
    require(pin(history_sha256) and digest(history) == history_sha256
            and pin(plan_sha256) and digest(plan) == plan_sha256, 'input identity mismatch')
    fields(history, 'schema version decisions')
    fields(plan, 'schema source_version target_version history_sha256 mappings')
    require(history['schema'] == 'zarc.change-history/1'
            and plan['schema'] == 'zarc.change-history-migration/1'
            and text(history['version']) and history['version'] == plan['source_version']
            and text(plan['target_version']) and plan['target_version'] != history['version']
            and plan['history_sha256'] == history_sha256, 'version or history mismatch')
    decisions, mappings = history['decisions'], plan['mappings']
    require(type(decisions) is list and 0 < len(decisions) <= 1024
            and type(mappings) is dict and len(mappings) <= 1024, 'invalid inventory')
    targets = set()
    for key, rule in mappings.items():
        require(text(key), 'invalid field identity')
        fields(rule, 'target impact owner')
        if rule['target'] is None:
            require(text(rule['impact']) and text(rule['owner']), 'loss requires impact and owner')
        else:
            require(text(rule['target']) and rule['target'] not in targets
                    and rule['impact'] is None and rule['owner'] is None, 'invalid or duplicate target')
            targets.add(rule['target'])
    seen, used, migrated, losses = set(), set(), [], []
    for decision in decisions:
        fields(decision, 'id evidence applicability fields')
        key = decision['id']
        require(text(key) and key not in seen and text(decision['applicability'])
                and type(decision['evidence']) is list and bool(decision['evidence'])
                and all(pin(p) for p in decision['evidence'])
                and len(set(decision['evidence'])) == len(decision['evidence'])
                and type(decision['fields']) is dict, 'invalid decision identity')
        seen.add(key)
        values = {}
        for name, value in decision['fields'].items():
            require(name in mappings, 'unmapped source field')
            used.add(name)
            rule = mappings[name]
            if rule['target'] is None:
                losses.append({'decision_id': key, 'field': name, 'impact': rule['impact'],
                               'owner': rule['owner'], 'original_value_sha256': digest(value)})
            else:
                values[rule['target']] = deepcopy(value)
        migrated.append({'id': key, 'evidence': list(decision['evidence']),
                         'applicability': decision['applicability'], 'fields': values,
                         'original_decision_sha256': digest(decision)})
    require(used == set(mappings), 'unused field mapping')
    payload = {'schema': 'zarc.migrated-change-history/1', 'version': plan['target_version'],
               'decisions': migrated, 'losses': losses, 'source_sha256': history_sha256,
               'plan_sha256': plan_sha256, 'rollback_status': 'ORIGINAL RETAINED',
               'development_verdict': 'HOLD' if losses else 'READY FOR REVIEW', 'acceptance': 'NOT RUN'}
    return {'record': payload, 'record_sha256': digest(payload), 'original': deepcopy(history)}


def rollback(result, *, expected_record_sha256, expected_history_sha256):
    fields(result, 'record record_sha256 original')
    require(pin(expected_record_sha256) and result['record_sha256'] == expected_record_sha256
            and digest(result['record']) == expected_record_sha256
            and result['record']['source_sha256'] == expected_history_sha256
            and pin(expected_history_sha256) and digest(result['original']) == expected_history_sha256,
            'rollback identity mismatch')
    return {'history': deepcopy(result['original']), 'history_sha256': expected_history_sha256,
            'rollback_status': 'ORIGINAL RESTORED', 'acceptance': 'NOT RUN'}
