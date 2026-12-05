# One-to-many candidate demonstrator (isolated prototype)

Status: synthetic development instrument for review only. Not a change to the
controlled requirements or architecture. Do not merge while the remediation
freeze or the relevant independent review gates remain in force.

## Scenario and executable scope

Extend DD-005 without changing its pinned input. The existing supplier inventory
changes its declared charge current from 250 A to 275 A. Three synthetic
recipient configurations have declared upper limits of 300, 260 and 275 A,
and minimum inverter efficiencies of 0.95, 0.96 and 0.97. The limits are
authored demonstration assumptions, not OEM specifications.

The existing H0 loader, schema validation, change-impact oracle, permission
processor, network guard, source snapshots and canonical serialization are
reused. The new recipient check module evaluates the declared values against
each recipient limit. It runs both a full recheck and a selective recheck.
Only this run's own passing synthetic observation may be retained, when the
dependency projection and recipient profile have not changed. No source
supplier evidence is transferred across configurations; existing H0 evidence
dispositions remain scoped to CFG-H0-001. Unknown applicability and missing
evidence remain unresolved. Recipient decisions are NOT_RECORDED, acceptance
NOT RUN, conformance C0.

The matched reference is a synthetic full recomputation of the same two checks,
not a commercial or incumbent tool workflow. Timings are local in-memory
measurements and must not be extrapolated to industrial engineering cost.
The expected count is six baseline observations, six full rechecks, three
selective rechecks and three retained observations. A PASS/FAIL here describes
only a declared-value comparison, not battery safety or vehicle compatibility
in operation. OEM-B's revised current is expected to exceed its limit.

## Run and inspect

Set PYTHONPATH as described in DD-008. From the repository root:

```sh
python -m engineering.local_exchange.one_to_many
python -m unittest tests.local_exchange.test_one_to_many -v
```

The command writes local outputs under build/one-to-many:

- summary.json: deterministic synthetic evidence, including H0 impact and all
  three recipient records, reference equivalence and actual check counts.
- OEM-A.json, OEM-B.json, OEM-C.json: individual synthetic scoped records;
  these are not admitted H1 exchange packages.
- benchmark.json: volatile elapsed timings and explicit NOT MEASURED cost state.

The sealed JSON records provide digest consistency, not signatures or
authentication. The combined summary is a local synthetic report, not a
disclosure package for actual organizations. No raw internal H0 package,
restricted supplier cost, audit entries or unrelated source data are exported.
The demonstration does not claim independent access control for real recipients.

## Candidate trace and remaining work

| Existing requirement | Demonstration relationship |
| --- | --- |
| ZARC-ENG-007, ZARC-ENG-008, ZARC-VER-021 | Reuses the H0-03 controlled-change oracle; no new acceptance |
| ZARC-ENG-009, ZARC-R3-VE-04 | Keeps observation and recipient decision separate |
| ZARC-ENG-018 | Reuses synthetic H0 disclosure filtering and a field allowlist |
| ZARC-R3-EC-01, ZARC-R3-EC-03 | Instruments a synthetic matched computation; incumbent pilot remains outstanding |

See the controlled register for the normative statements and acceptance scope.
This is a candidate trace for discussion, not an update to DD-006 or the
controlled requirement allocation.

Before promotion: complete independent review and freeze disposition, establish
actual recipient authorization, agree contractual scope and permitted export,
pin native tool and execution identities, compare the real incumbent workflow
on equal obligations, validate independent H1 handoff, and separately admit
any Renode, QEMU, SIL Kit or physical configuration. No simulation or runtime
telemetry integration is claimed by this slice.

## Offline recipient review (synthetic)

Run `python -m engineering.local_exchange.recipient_review --help` for the
recipient-side CLI. Supply an independently obtained expected record digest
and source manifest digest, the recipient identifier and the local synthetic
profile file. A digest pin is not a signature; do not derive trust merely from
the delivered envelope. The importer refuses inconsistent scope, nested
digests, unexpected fields, comparisons and producer-authored acceptance.

With an authorized copy of the synthetic supplier workspace, pass
`--workspace tests/fixtures/local-engineering/supplier-workspace` to independently
recompute the declared values and dependency projections for each check in
both revisions. This uses the existing read-only validation and permission
processing; it cannot establish authenticity, a physical result or independent
organization participation. A retained observation must match the active
dependency projection and the original passing result. Without the workspace,
reference equivalence remains explicitly unverified.

Run `python -m unittest tests.local_exchange.test_recipient_review -v` for the
positive and negative importer cases. The review record keeps recipient
acceptance NOT RUN and conformance C0. This is a local synthetic instrument,
not H1 admission, a real authorization system, or a data-loss prevention tool.

## Repeated local exchange campaign

```sh
python -m engineering.local_exchange.one_to_many_campaign --repeats 3
python -m unittest tests.local_exchange.test_one_to_many_campaign -v
```

The campaign executes the producer and full reference, then recomputes each
recipient's permitted observations from the pinned local workspace. It refuses
non-deterministic evidence, missing recipient coverage and changed input pins.
It binds the source, profile, case and three executing module file digests.
It writes a deterministic, digest-bound report, recipient review records and a
separate volatile timing report under `build/one-to-many-campaign`.

The loopback uses pins acquired locally from the synthetic input and output;
it is not independent delivery authorization. Repeated check counts and
minimum/median/maximum timings are reported without converting them into
money or extrapolating them to a real tool workflow. A complete loopback
includes the full reference computation and is not a selective-only latency
measurement. The timing report binds the campaign digest; neither is a
signature or an approval.

### Candidate verification links

| Requirement | Candidate implementation | Test |
| --- | --- | --- |
| ZARC-ENG-007, ZARC-ENG-008, ZARC-VER-021 | one_to_many.py and existing H0 impact engine | test_one_to_many.py |
| ZARC-ENG-009, ZARC-R3-VE-04 | recipient_review.py | test_recipient_review.py |
| ZARC-ENG-018, ZARC-INT-002.1 | recipient_review.py and H0 disclosure processor | test_recipient_review.py |
| ZARC-R3-EC-01, ZARC-R3-EC-03 | one_to_many_campaign.py | test_one_to_many_campaign.py |

These links describe developer test intent, not requirement acceptance or
coverage closure. The independent H1 recipient and incumbent-tool comparison
remain external obligations.

## Separate signed synthetic review action

`recipient_decision.py` prepares an explicit reviewer-authored synthetic
action (defer, retest required, or complete the local synthetic review).
The action is separate from the producer and recipient observation records.
The existing engineering-services Ed25519 trust provider signs and verifies
canonical bytes; an externally selected public-key digest, expected recipient,
reviewer and review digest are required for verification. A valid signature
does not by itself prove actual organizational authority. Review completion
is refused if any declared result is unresolved or the local source has not
been matched. Product acceptance is never an available action.

The tests use ephemeral OpenSSL development keys in temporary directories.
No private key, real supplier data, credential or approval is stored in the
repository. Run `python -m unittest tests.local_exchange.test_recipient_decision -v`
with the same OpenSSL provider used by the existing signed-record tests.
Candidate relationship: ZARC-ENG-009, ZARC-EVD-002 and ZARC-R3-VE-04; independent
organizations and production authorization remain outside this synthetic scope.
