<!-- SPDX-License-Identifier: Apache-2.0 -->
# OAIF outcome categories vs the downstream status enums — orthogonal axes (2026-12-24)

- Record type: dated interface-relationship record. It maps nothing, unifies nothing and asserts nothing
  in CI. It is prose, deliberately, because the mapping is the authority's to publish.
- Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-24`, transcribing actor `DELEGATED_AGENT`. No human acted
  as author, reviewer or approver of this record; no certification or acceptance is claimed.
- Finding keys: stable `X1::X1-007`; register id at authoring time `PRD-016` (numeric ids move on register
  consolidation — the stable key is durable). Sibling row `O1::O1-015` records the same gap from the
  Studio side and is not closed by this note.
- Trees measured: ZARC `main` = `27994bcd6bfbc629b348055bcaeadd65d79fbc08`; ZARC-Studio `main` =
  `0ae7930308a437a42ac9bb1716f83c4b0bed94cb`.

## 1. The upstream vocabulary

`OAIF:specification/core.md:77` (vendored in this repository byte-identically at
`docs/upstream/oaif-2.0.0/specification/core.md:77`) states, verbatim:

> Common outcome categories: accepted, succeeded, rejected, failed, cancelled, timeout, unavailable,
> invalid, unauthorized, stale, unsupported, conflict. Their wire code, retries, correlation,
> cancellation races, deadline handling and result retrieval must be specified by the relevant binding;
> a successful transport response never implies domain success.

Two properties of that sentence govern everything below. It is an **outcome** vocabulary — what one
contracted call ended as — and it expressly leaves the wire encoding, retries and correlation to "the
relevant binding". It does not define a state machine and it does not license a consumer to invent the
mapping.

## 2. What the two downstream surfaces actually hold, measured

ZARC's OAIF integration carries **no** outcome vocabulary. At `27994bcd6`:

```
$ git grep -c OUTCOME -- src/engineering/integration/oaif_candidate
(no output: no match)
```

Positive control in the same tree, proving the probe finds the token where it exists —
`git grep -l OUTCOME -- src` returns, among others, `src/engineering/integration/e06_lifecycle_campaign.py`,
`src/engineering/local_exchange/prepared_pilot.py`, `src/engineering/services/lifecycle_supervision.py`,
`src/engineering/simulation/protocol_admission.py`, `src/engineering/simulation/transport_contracts.py`.
Those are ZARC-internal lifecycle tokens, not an OAIF binding of `core.md:77`.

Studio holds three closed enums, in `core/contracts.mjs`:

| Line | Enum | Values |
| --- | --- | --- |
| `:54` | `OPERATION_STATUS` | `queued`, `running`, `succeeded`, `failed`, `cancelled` |
| `:55` | `FINAL_OPERATION_STATUS` | `succeeded`, `failed`, `cancelled` |
| `:58` | `PROVIDER_HEALTH` | `ok`, `degraded`, `unavailable`, `unknown` |

`queued` and `running` have no counterpart in the `core.md:77` list; `ok`, `degraded` and `unknown` have no
counterpart either; and nine of the twelve outcome categories
(`accepted`, `rejected`, `timeout`, `invalid`, `unauthorized`, `stale`, `unsupported`, `conflict` — plus
`unavailable`, which collides with a health value and not with an outcome) appear in neither Studio enum.
So the lists are neither supersets nor subsets of one another, which is the factual content of the finding.

## 3. The stated relationship: different axes, not two names for one thing

- **OAIF outcome categories** describe the terminal result of one contracted operation, and are produced by
  the binding that carries the call.
- **`OPERATION_STATUS`** describes where an operation is in the provider's own lifecycle. `queued` and
  `running` are progress states, not outcomes; the subset that is terminal is exactly
  `FINAL_OPERATION_STATUS` (`:55`), which is why those three spellings coincide with three outcome
  categories. The coincidence is a shared vocabulary for terminality, not an established mapping: nothing
  in Studio records that a Studio `failed` is an OAIF `failed` rather than an OAIF `error`-class result
  carrying an `invalid`, `timeout` or `unavailable` outcome.
- **`PROVIDER_HEALTH`** is a third axis: the standing condition of a provider, independent of any single
  operation. A provider can report `degraded` while every operation `succeeded`, or `ok` while an operation
  returns `unavailable`. `PROVIDER_HEALTH.unavailable` and the outcome `unavailable` share a spelling and
  not a meaning.
- Consequence, stated rather than assumed: a ZARC or Studio consumer may not translate between these
  surfaces by string equality. `core.md:77` assigns the wire encoding and the retry/correlation semantics to
  the relevant binding, so an authoritative mapping arrives only when the authority publishes that binding.

## 4. Scope of this record

- This note is the acceptance's "state explicitly that these are orthogonal axes" limb. The alternative
  limb — a written and tested mapping — is **not** taken here, because the mapping is a binding-level
  decision of the specification authority and neither consumer may author it unilaterally.
- Nothing was unified: `OPERATION_STATUS`, `FINAL_OPERATION_STATUS` and `PROVIDER_HEALTH` keep their values,
  and no ZARC enum was introduced. No CI assertion over the enums was added: asserting a mapping in a gate
  would manufacture the authority's decision and would weaken the gate's meaning.
- OAIF was not edited; Studio's `core/contracts.mjs` was not edited. The sibling Studio-side note lives in
  that repository's `docs/`.
- Re-measure the counts before quoting them; they are tip-relative.
