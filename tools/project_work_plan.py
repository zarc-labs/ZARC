# SPDX-License-Identifier: MIT
"""Validate a candidate alpha work-package schedule without inferring completion."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re

# Proposed sequencing for the 18 alpha packages, not #408 technology WP IDs.
DEPENDENCIES = {
    1: tuple(range(2, 17)), 2: (), 3: (), 4: (3,), 5: (4,),
    6: (3, 7, 9), 7: (3,), 8: (4, 7), 9: (3,), 10: (5, 8),
    11: (4, 8), 12: (8, 10), 13: (4, 7), 14: (3, 5, 9),
    15: (5, 9, 14), 16: (5, 7, 8), 17: (1,), 18: (1,),
}
ROLES = {1: 'C', 2: 'C', 3: 'C', 4: 'A', 5: 'A', 6: 'B', 7: 'A',
         8: 'A', 9: 'C', 10: 'A', 11: 'A', 12: 'B', 13: 'B', 14: 'C',
         15: 'C', 16: 'A', 17: 'External', 18: 'External'}
FIELDS = {'wp', 'owner', 'start', 'target', 'effort_hours', 'state', 'evidence'}
STATES = {'NOT STARTED', 'IN PROGRESS', 'IMPLEMENTED NOT RUN', 'VERIFIED SCOPED', 'BLOCKED'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_register(raw):
    rows = {}
    for line in raw.decode('utf-8').splitlines():
        if not re.match(r'^\| \d', line):
            continue
        cells = [x.strip() for x in line.strip('|').split('|')]
        require(len(cells) == 3 and all(cells) and re.fullmatch(r'\d{2}', cells[0]), 'invalid register row')
        key = int(cells[0])
        require(key not in rows, 'duplicate package')
        rows[key] = {'name': cells[1], 'exit_evidence': cells[2]}
    require(set(rows) == set(DEPENDENCIES), 'alpha package inventory changed')
    return rows


def day(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value), 'invalid date')
    return date.fromisoformat(value)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def report(raw, plan, revision, as_of):
    rows = parse_register(raw)
    require(re.fullmatch(r'[0-9a-f]{40}', revision), 'invalid revision')
    digest = hashlib.sha256(raw).hexdigest()
    require(isinstance(plan, dict) and set(plan) == {'revision', 'register_sha256', 'packages'}, 'invalid plan')
    require(plan['revision'] == revision and plan['register_sha256'] == digest, 'stale plan inputs')
    require(isinstance(plan['packages'], list), 'packages must be a list')
    supplied = {}
    for item in plan['packages']:
        require(isinstance(item, dict) and set(item) == FIELDS, 'invalid package fields')
        key = item['wp']
        require(type(key) is int and key in rows and key not in supplied, 'invalid or duplicate package ID')
        require(item['owner'] is None or isinstance(item['owner'], str) and item['owner'].strip(), 'invalid owner')
        require(isinstance(item['state'], str) and item['state'] in STATES, 'invalid state')
        start, target = (day(item[k]) if item[k] is not None else None for k in ('start', 'target'))
        require(start is None or target is None or start <= target, 'inverted schedule')
        effort = item['effort_hours']
        require(effort is None or type(effort) is int and effort >= 0, 'invalid effort')
        evidence = item['evidence']
        require(evidence is None or isinstance(evidence, str) and re.fullmatch(r'[0-9a-f]{64}', evidence), 'invalid evidence digest')
        supplied[key] = item
    output = []
    for key, row in sorted(rows.items()):
        item = supplied.get(key)
        reasons = []
        if item is None:
            reasons.append('plan missing')
        else:
            for field in ('owner', 'start', 'target', 'effort_hours'):
                if item[field] is None:
                    reasons.append(field + ' missing')
            if item['target'] and day(item['target']) < as_of:
                reasons.append('target elapsed; confirm status')
            if item['state'] == 'VERIFIED SCOPED' and not item['evidence']:
                reasons.append('claimed scoped verification lacks evidence')
        prerequisites = [p for p in DEPENDENCIES[key] if not (p in supplied and supplied[p]['state'] == 'VERIFIED SCOPED' and supplied[p]['evidence'])]
        if prerequisites:
            reasons.append('prerequisite verification inputs missing')
        if key in (17, 18):
            reasons.append('external authorization or independent evidence required')
        if item and item['start']:
            for p in DEPENDENCIES[key]:
                prior = supplied.get(p)
                if prior and prior['target'] and day(item['start']) < day(prior['target']):
                    reasons.append(f'proposed start overlaps WP{p:02} target')
        output.append(dict(wp=key, **row, proposed_role=ROLES[key], proposed_dependencies=list(DEPENDENCIES[key]),
                           missing_prerequisites=prerequisites, plan=item, status='HOLD' if reasons else 'PLAN INPUTS PRESENT',
                           reasons=reasons, acceptance='NOT RUN'))
    return dict(revision=revision, register_sha256=digest, as_of=as_of.isoformat(),
                packages=output, holds=sum(r['status'] == 'HOLD' for r in output), acceptance='NOT RUN')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('register', 'plan', 'revision', 'as-of', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    paths = [Path(p).resolve() for p in (args.register, args.plan, args.output)]
    require(len(set(paths)) == 3, 'input and output paths must be distinct')
    raw, plan = paths[0].read_bytes(), paths[1].read_bytes()
    result = report(raw, json.loads(plan, object_pairs_hook=unique_object), args.revision, day(args.as_of))
    result['plan_sha256'] = hashlib.sha256(plan).hexdigest()
    with paths[2].open('x', encoding='utf-8') as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write('\n')
    return 1 if result['holds'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
