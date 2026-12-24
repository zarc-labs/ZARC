<!-- SPDX-License-Identifier: Apache-2.0 -->
# Owner-delegated decision — 2026-12-24 (implementation-assessment pin re-key)

- Record type: dated owner-decision record executed under delegation (`DELEGATED_AGENT` provenance).
- Provenance: `DELEGATED_AGENT_OWNER_DECISIONS_2026-12-24`
- Decision authority: estate owner directive of **2026-12-24**, that all 89 failing
  implementation-assessment records be re-keyed onto the live repository layout.
- Transcribing actor: `DELEGATED_AGENT`. No human acted as author, reviewer or approver of the
  re-key itself; the owner supplied the direction, this agent supplied the mapping.
- Tracked as: ZARC issue #1715 (one of the two red legs of the consolidated CI verdict).

## 1. What was measured before any edit

At base `5fb3c33e011c42ddf763127b75eff42d744ff9e6`, with the command

```
python -m engineering pipeline generate-implementation-register --out build/register
```

the leg exited 1 with `ValueError: review omits candidate file identities: ZARC-SVC-015`. The
rejection is `src/engineering/tooling/pipeline/assess_implementation.py:205-207`, which requires
every path named by a record's own `candidate_link` to be a key of that record's `reviewed_files`.

Counted directly over `docs/design/engineering-services/implementation-assessments.json` (428
records, schema `zarc.implementation-assessments/2`):

- **89** records failed the containment rule; **91** offending path occurrences; **9** distinct
  live paths; **0** ambiguous or unresolved mappings.
- **0** records named a `candidate_link` path that is untracked at HEAD, so every offender was a
  stale *pin key*, not a stale candidate link.
- The 89 offenders carried pre-de-versioning keys (`docs/architecture/5.0.0/…`,
  `docs/requirements/5.0.0/README.md`, `docs/verify_requirements_5.py`) while their own
  `candidate_link` named the de-versioned live path.

## 2. What was decided and what was executed

Executed in commit `f54106ca6`: for each of the 89 records, the single pin key that blocked that
record's own containment was renamed to the live path that the same record names in
`candidate_link`. The mapping was derived per record — untracked-at-HEAD pin keys of that record
whose de-versioned form equals the linked path — and not by a global text replacement of version
numbers or paths. The nine distinct pairs are enumerated in §3. 89 lines of the register changed;
each change is a key string on one pin line.

## 3. The mapping actually applied (9 distinct pairs, 89 record-level moves)

| pin key before | pin key after | records moved |
| --- | --- | --- |
| `docs/architecture/5.0.0/06-software-design.md` | `docs/architecture/06-software-design.md` | 63 |
| `docs/architecture/5.0.0/08-interfaces.md` | `docs/architecture/08-interfaces.md` | 15 |
| `docs/architecture/5.0.0/21-vv-strategy.md` | `docs/architecture/21-vv-strategy.md` | 3 |
| `docs/architecture/5.0.0/30-deployment-profiles.md` | `docs/architecture/30-deployment-profiles.md` | 2 |
| `docs/verify_requirements_5.py` | `docs/verify_requirements.py` | 2 |
| `docs/architecture/5.0.0/views/README.md` | `docs/architecture/views/README.md` | 1 |
| `docs/architecture/5.0.0/15-ai.md` | `docs/architecture/15-ai.md` | 1 |
| `docs/architecture/5.0.0/09-network.md` | `docs/architecture/09-network.md` | 1 |
| `docs/requirements/5.0.0/README.md` | `docs/requirements/README.md` | 1 |

Every "after" key is tracked at the base revision. Keys that no `candidate_link` names were left
alone: 1,132 versioned pin occurrences across 10 distinct keys remain in the register after the move,
because they record bytes that were reviewed at a historical revision, and renaming them would assert
a review of a path nobody looked at.

## 4. Digest integrity — what this decision does NOT authorise

No digest value was rewritten, recomputed, refreshed or "repaired". The multiset of pin digests in
the register is byte-identical before and after the re-key; only JSON object keys moved. A pin is a
claim about bytes a reviewer inspected, and this delegation covers path identity only.

The re-key was expected to be digest-neutral and it is not. `verify_assessment_pins` checks each pin
against the bytes committed at the record's *own* `reviewed_base`, and the de-versioned paths did not
exist at those bases. After the re-key the gate reports **89** `ABSENT_AT_REVIEWED_BASE` identity
findings (before: 0), so the pin leg turns red where the register leg turns green. The only ways to
make that green again are to recompute digests, to move `reviewed_base`, or to add a
`pin_validation` block whose only permitted reason (`PIN_DIGEST_HASHED_CRLF_WORKING_COPY_BYTES`)
would be false here. **All three were refused.** This record authorises neither, and the red leg is
reported rather than manufactured away.

## 5. What stays untouched

- `acceptance` remains `NOT RUN` everywhere it appears: in the re-keyed records, in the drift
  ledger `docs/design/engineering-services/implementation-assessment-pin-drift.json`, and in every
  report the gates print.
- The drift ledger was regenerated by its own generator (`verify-assessment-pins --refresh-ledger`),
  never hand-edited. It is a recomputation of drift facts over the re-keyed keys; its meaning string
  and `not_evidence_of` list are unchanged.
- Two checked-in generated surfaces that digest this register were re-derived by their own generators
  and committed: the master RTM (`python -m engineering evidence master-rtm`; only the input digest
  lines moved, in `docs/traceability/manifest.json`, `docs/traceability/reports/coverage.json` and
  `docs/traceability/reports/traceability-metrics.md` — no row, count or status changed), and the
  dated review register (`python -m engineering governance review-register --write --staged
  --date 2026-12-18 --replace-existing`, which carries no row for itself and so closes the wave).
  Both are recomputations of file identities the tools hash; neither is a review pin, and neither was
  hand-edited.
- No `reviewer`, `review_date`, `approver`, `signer` or signature field was written anywhere in this
  wave, in any record, ledger row, register row or commit message. None was supplied.
- `docs/requirements/approval.json` is untouched; no release, tag, branch, pull request or push was
  created by this change.
- The historical review bases and dispositions of all 89 records are unchanged, so the re-key neither
  validates nor invalidates any technical finding; it only lets the register be built.

## 6. Honest limits

A key move is a housekeeping act on an *index of reviewed bytes*, not a re-review. An agent-authored
record is not an independent human review. The 89 records still describe bytes at revisions other
than HEAD, and `reviewed_rows` still marks them stale for changed controlled inputs; the re-key makes
the register constructible, not current.
