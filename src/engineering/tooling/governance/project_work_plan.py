# SPDX-License-Identifier: Apache-2.0
"""Validate a candidate alpha work-package schedule without inferring completion."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re

FIELDS = {'wp', 'owner', 'start', 'target', 'effort_hours', 'state', 'evidence'}
STATES = {'NOT STARTED', 'IN PROGRESS', 'IMPLEMENTED NOT RUN', 'VERIFIED SCOPED', 'BLOCKED'}
ROLE_NAMES = {'A', 'B', 'C', 'External'}
SEQUENCE_FIELDS = ['wp', 'dependencies', 'proposed_role']
EVIDENCE_FIELDS = {'wp', 'digest', 'verified_by', 'verified_on'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_register(raw):
    """Read the controlled work-package register; it is the package inventory."""
    rows = {}
    for line in raw.decode('utf-8').splitlines():
        if not re.match(r'^\| \d', line):
            continue
        cells = [x.strip() for x in line.strip('|').split('|')]
        require(len(cells) == 3 and all(cells) and re.fullmatch(r'\d{2}', cells[0]), 'invalid register row')
        key = int(cells[0])
        require(key not in rows, 'duplicate package')
        rows[key] = {'name': cells[1], 'exit_evidence': cells[2]}
    require(set(rows) == set(range(1, 19)), 'alpha package inventory changed')
    return rows


def require_acyclic(rows):
    state = {}

    def visit(key):
        status = state.get(key)
        require(status != 'VISITING', 'dependency cycle through WP%02d' % key)
        if status == 'DONE':
            return
        state[key] = 'VISITING'
        for dependency in rows[key]['dependencies']:
            visit(dependency)
        state[key] = 'DONE'

    for key in sorted(rows):
        visit(key)


def parse_sequence(raw):
    """Read the sequencing register that carries dependencies and proposed roles.

    These were tables in this module; a proposal held in tool source cannot be
    reviewed, versioned or corrected without editing the analyser.
    """
    lines = [line for line in raw.decode('utf-8').splitlines() if line.strip()]
    require(lines, 'empty sequence register')
    require([cell.strip() for cell in lines[0].split(',')] == SEQUENCE_FIELDS, 'invalid sequence header')
    rows = {}
    for line in lines[1:]:
        cells = [cell.strip() for cell in line.split(',')]
        require(len(cells) == 3 and re.fullmatch(r'\d{2}', cells[0]), 'invalid sequence row')
        key = int(cells[0])
        require(key not in rows, 'duplicate sequence package')
        require(cells[2] in ROLE_NAMES, 'invalid proposed role')
        dependencies = ()
        if cells[1] != '-':
            parts = cells[1].split(';')
            require(all(re.fullmatch(r'\d{2}', part) for part in parts), 'invalid dependency identity')
            dependencies = tuple(int(part) for part in parts)
            require(len(set(dependencies)) == len(dependencies), 'duplicate dependency')
        rows[key] = {'dependencies': dependencies, 'proposed_role': cells[2]}
    require(rows, 'empty sequence register')
    for key, row in rows.items():
        require(key not in row['dependencies'], 'package depends on itself')
        require(set(row['dependencies']) <= set(rows), 'dependency outside the register')
    require_acyclic(rows)
    return rows


def day(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value), 'invalid date')
    return date.fromisoformat(value)


def parse_evidence(document, rows, as_of):
    """Records that a named verifier checked a package's retained evidence.

    A declared state plus a digest reference says what a package claims about
    itself; only an external verification record can support a prerequisite.
    """
    require(isinstance(document, dict) and set(document) == {'revision', 'entries'},
            'invalid evidence register')
    require(isinstance(document['revision'], str) and re.fullmatch(r'[0-9a-f]{40}', document['revision']), 'invalid evidence revision')
    require(isinstance(document['entries'], list), 'evidence entries must be a list')
    verified = {}
    for item in document['entries']:
        require(isinstance(item, dict) and set(item) == EVIDENCE_FIELDS, 'invalid evidence fields')
        key = item['wp']
        require(type(key) is int and key in rows, 'evidence for an unknown package')
        require(isinstance(item['digest'], str) and re.fullmatch(r'[0-9a-f]{64}', item['digest']),
                'invalid evidence digest')
        require(isinstance(item['verified_by'], str) and item['verified_by'].strip(), 'invalid verifier')
        require(day(item['verified_on']) <= as_of, 'evidence verified after the report date')
        require(key not in verified, 'duplicate evidence for a package')
        verified[key] = item
    return verified


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def prerequisite_readiness(key, sequence, supplied, verified):
    """Readiness of every declared prerequisite, with the reason when it is not.

    A prerequisite is ready only when its plan record claims scoped
    verification, the claimed digest is the digest a named verifier recorded,
    that verifier is named differently from the declared package owner, and the
    record is not dated after this report. These declarations do not authenticate
    verifier identity, independence, evidence authenticity or acceptance.
    """
    readiness = []
    for dependency in sequence[key]['dependencies']:
        item = supplied.get(dependency)
        entry = verified.get(dependency)
        if item is None:
            reason = 'prerequisite plan missing'
        elif item['state'] != 'VERIFIED SCOPED':
            reason = 'prerequisite not verified: ' + item['state']
        elif not item['evidence']:
            reason = 'prerequisite evidence not recorded'
        elif entry is None:
            reason = 'prerequisite evidence not independently validated'
        elif entry['digest'] != item['evidence']:
            reason = 'validated digest differs from declared digest'
        elif not item['owner']:
            reason = 'prerequisite owner not recorded'
        elif entry['verified_by'].strip().casefold() == item['owner'].strip().casefold():
            reason = 'prerequisite evidence verified by its own owner'
        else:
            reason = None
        readiness.append({'wp': dependency, 'ready': reason is None, 'reason': reason})
    return readiness


def report(raw, sequence_raw, plan, evidence, revision, as_of):
    rows = parse_register(raw)
    sequence = parse_sequence(sequence_raw)
    require(set(rows) == set(sequence), 'alpha package inventory changed')
    verified = parse_evidence(evidence, sequence, as_of)
    require(re.fullmatch(r'[0-9a-f]{40}', revision), 'invalid revision')
    digest = hashlib.sha256(raw).hexdigest()
    require(isinstance(plan, dict) and set(plan) == {'revision', 'register_sha256', 'packages'}, 'invalid plan')
    require(plan['revision'] == revision and plan['register_sha256'] == digest, 'stale plan inputs')
    require(evidence['revision'] == revision, 'stale evidence register')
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
        evidence_digest = item['evidence']
        require(evidence_digest is None or isinstance(evidence_digest, str)
                and re.fullmatch(r'[0-9a-f]{64}', evidence_digest), 'invalid evidence digest')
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
        readiness = prerequisite_readiness(key, sequence, supplied, verified)
        prerequisites = [row['wp'] for row in readiness if not row['ready']]
        if prerequisites:
            reasons.append('prerequisite verification inputs missing')
        if key in (17, 18):
            reasons.append('external authorization or independent evidence required')
        if item and item['start']:
            for p in sequence[key]['dependencies']:
                prior = supplied.get(p)
                if prior and prior['target'] and day(item['start']) < day(prior['target']):
                    reasons.append(f'proposed start overlaps WP{p:02} target')
        output.append(dict(wp=key, **row, proposed_role=sequence[key]['proposed_role'],
                           proposed_dependencies=list(sequence[key]['dependencies']),
                           missing_prerequisites=prerequisites, prerequisite_readiness=readiness,
                           plan=item, status='HOLD' if reasons else 'PLAN INPUTS PRESENT',
                           reasons=reasons, acceptance='NOT RUN'))
    return dict(revision=revision, register_sha256=digest,
                sequence_sha256=hashlib.sha256(sequence_raw).hexdigest(),
                evidence_sha256=hashlib.sha256(json.dumps(evidence, sort_keys=True).encode('utf-8')).hexdigest(),
                as_of=as_of.isoformat(), packages=output,
                holds=sum(r['status'] == 'HOLD' for r in output), acceptance='NOT RUN')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('register', 'sequence', 'plan', 'evidence', 'revision', 'as-of', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    paths = [Path(p).resolve() for p in
             (args.register, args.sequence, args.plan, args.evidence, args.output)]
    require(len(set(paths)) == 5, 'input and output paths must be distinct')
    raw, sequence_raw, plan_raw, evidence_raw = (path.read_bytes() for path in paths[:4])
    result = report(raw, sequence_raw, json.loads(plan_raw, object_pairs_hook=unique_object),
                    json.loads(evidence_raw, object_pairs_hook=unique_object), args.revision, day(args.as_of))
    result['plan_sha256'] = hashlib.sha256(plan_raw).hexdigest()
    result['evidence_file_sha256'] = hashlib.sha256(evidence_raw).hexdigest()
    with paths[4].open('x', encoding='utf-8') as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write('\n')
    return 1 if result['holds'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
