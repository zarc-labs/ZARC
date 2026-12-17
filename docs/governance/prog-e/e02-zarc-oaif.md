# E02 — ZARC–OAIF integration (Programme E, Wave 1)

Status: DRAFT / NON-NORMATIVE integration preparation. Branch
`prog-e/e02-zarc-oaif-integration`, base ZARC `origin/main 8101c5bd`.
This track adds new files only; it edits no existing ZARC file and writes
nothing into the sibling OAIF checkout.

## Purpose

Plan §7.2 asks ZARC to connect approved OAIF semantics to its runtime through
complete typed interfaces, lifecycle behavior, observation handling,
negotiation and communication adapters, so that ZARC's existing synthetic OAIF
review integrations evolve into qualified software consumers rather than
remaining isolated demonstration modules.

"Approved OAIF semantics" does not exist yet: Programme D is still running and
no OAIF contract carries normative admission. This track therefore builds the
consumer scaffold against the OAIF DRAFT contracts and compares it with the
MIT experimental candidate `candidates/0.1.0-candidate.1`. Qualified-consumer
status is NOT claimed; normative admission is recorded as a PENDING
prerequisite throughout.

## Existing synthetic integration (read-only reference, unchanged)

ZARC main already contains synthetic OAIF review integrations that this track
inspected but did not modify:

- `src/engineering/simulation/oaif_review.py`, `oaif_host_review.py`,
  `oaif_collection_review.py` — pinned, read-only projections of ZARC
  diagnostic/memory/host evidence into OAIF draft review contracts
  (`draft.oaif.diagnostic-correlation/1`, `draft.oaif.resource-measurement/1`)
  with `normative_admission: false` and `acceptance: "NOT RUN"`.
- `src/engineering/tooling/verification/check_oaif_consumer_review.py` and
  the `oaif_*` verification companions — offline cross-repository review
  runners over pinned OAIF/ZARC/Studio checkouts.
- `tests/simulation/test_oaif_*.py`, `tests/test_oaif_consumer_review.py` —
  their committed fixtures.

The new package deliberately does not duplicate these projections. It adds
the missing consumer-side direction: ZARC acting as a typed *consumer* of OAIF
draft contracts (admission, sequencing, lifecycle, negotiation), which is the
direction §7.2 requires for qualified consumers.

## New package: `src/engineering/integration/oaif_consumer/`

Typed interface adapter, consumer-scope, in-process only (no network, no
installs, no subprocesses, no writes to the sibling checkout):

- `contracts.py` — resolves the OAIF checkout via the `OAIF_ROOT` environment
  variable, defaulting to the first existing candidate among `../OAIF` and
  `../../OAIF` relative to the ZARC repository root (standard sibling layout
  first, nested-worktree layout second). The
  checkout is read-only: schema, specification, vector and registry files are
  hashed (SHA-256) and parsed, never modified. When the checkout is absent the
  surface resolves to an explicit SKIP with a reason instead of raising.
  Also resolves the OAIF HEAD commit from local `.git` metadata
  (best-effort; `UNAVAILABLE` on failure) and compares the MIT experimental
  candidate `0.1.0-candidate.1` (manifest self-declared delivery digest
  re-verified against the actual `delivery.json` bytes).
- `observation.py` — typed admission of `draft.oaif.observation/1` and
  `draft.oaif.observation-envelope/1` parsed records (strict types; booleans
  are not integers; fractional floats refused), clock-quality-to-envelope
  projection, the declared-domain freshness policy (future/stale/lost never
  inferred from a label), and the bounded explicit stream-sequencing registry
  (explicit registration, explicit epoch replacement retaining retired
  epochs; refusals preserve all state).
- `lifecycle.py` — review-only models of `draft.oaif.clock-quality/1`
  (ceil drift growth, sticky source loss, latched regression/overflow loss,
  INVALID preserves state), `draft.oaif.record-sequence/1` (strict sequence,
  no timestamp regression, gaps allowed, epoch changes external) and
  `draft.oaif.service-lifecycle/1` (validated dependency registry,
  precondition/deadline checks, dependency-gated READY, transitive
  DEGRADED propagation; refusal never mutates state). No clock I/O, no
  vehicle effects, no hardware actions on timeout.
- `negotiation.py` — `draft.oaif.compatibility/1` (greatest exact common
  revision, intersection feature set, no fallback) and
  `draft.oaif.negotiated-admission/1` (registry digest agreement on both
  sides, shared representation, mutually offered required features; greatest
  numerical revision then lexicographically first shared representation; no
  implicit version conversion). Includes the consumer endpoint declaration
  (semantic digest = SHA-256 of the draft schema file bytes — a declared
  consumer-side convention, not an OAIF registry admission) and
  `admit_with_context` (unsupported selections are refused, never coerced).
  Negotiation authenticates nothing and grants no actuation authority.
- `report.py` — every output is wrapped with fixed markers:
  `normative_admission: false`, `qualified_consumer: false`,
  `acceptance: "NOT RUN"`, `independent_review: "NOT RUN"`,
  `physical_qualification: "NOT RUN"`, `network: "NOT_USED"`,
  `normative_approval: "PENDING (Programme D admission outstanding)"`, plus a
  canonical-JSON content digest via `engineering.local_exchange.serialization`.
- `consumer.py` — `OaifConsumer` facade tying surface resolution, observation
  handling, negotiation and candidate comparison together; degrades to SKIP
  with an explicit reason when the OAIF checkout is absent.

## Tests

- `tests/test_e02_oaif_consumer.py` — unit tests over in-process fixtures
  only; no OAIF checkout required.
- `tests/test_e02_oaif_contract_surface.py` — integration tests that consume
  the sibling checkout's real review vectors
  (`draft-observation-v1.json` 38 vectors, `draft-observation-envelope-v1.json`
  10, `draft-stateful-v1.json` clock/sequence/service/compatibility sections,
  `draft-negotiated-admission-v1.json` 5), the registry-bound admission flow,
  the candidate comparison and the consumer negotiation flow. All SKIP with an
  explicit reason when no default OAIF candidate (`../OAIF`, then
  `../../OAIF` relative to the repository root) resolves.

Agreement with OAIF review vectors demonstrates illustrative semantic
consistency only — not independent organizational review, not normative
admission, not qualified-consumer status.

## Usage

```python
from engineering.integration.oaif_consumer import OaifConsumer

consumer = OaifConsumer()            # OAIF_ROOT env var, default ../OAIF or ../../OAIF
if consumer.status == "SKIPPED":
    print(consumer.skip_reason)      # explicit reason, never fabricated
result = consumer.negotiate_with_peer(peer_endpoint)
print(result["record"]["normative_admission"])   # False
```

Run tests with `PYTHONPATH=src` from the worktree root (the documented ZARC
editable-install hazard).

## PENDING prerequisites and integration items

- PENDING: Programme D OAIF normative admission — until then no output of this
  package may be treated as approved semantics, and qualified-consumer status
  must not be claimed.
- PENDING: merged B/C increments for integrated execution beyond the current
  trees (Wave-1 rule: anything not executable here is recorded PENDING or
  NOT RUN, never fabricated).
- Integration items are listed in `e02-track-report.md` and the PR body.