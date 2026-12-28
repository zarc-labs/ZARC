# Zonal deployment record (generated)

Regenerate: `python -m engineering architecture zonal-deployment-record --write`  
Refuse drift: `python -m engineering architecture zonal-deployment-record --check`

Every JSON file in this directory is a byte-exact instance of a schema already named in
`src/engineering/platform/`. No new zonal dialect is defined here and none of these bytes is
hand-typed: they are the values the platform reviewers return for
`engineering.platform.automotive_stack.REFERENCE_STACK`.

| file | schema | derived from |
| --- | --- | --- |
| `deployment.json` | `zarc.automotive-stack/1` | `automotive_stack.REFERENCE_STACK` |
| `placement-review.json` | `zarc.zonal-placement-review/1` | `zonal_placement.review()` |
| `deployment-review.json` | `zarc.automotive-stack-review/1` | `automotive_stack.review()` |
| `zone-vocabulary-binding.json` | derived view, governs nothing | the three records above + the pinned contract + `simulation/virtual-lab` |
| `vehicle-mode-timeline.json` | derived view, governs nothing | `services/vehicle_mode.py` (`zarc.vehicle-mode-policy/1` is not instantiated in-tree) |

## Declared versus executed

* placement review: `coverage.claim` = `DECLARED_ONLY`, `supported` =
  `False`, `exercised` = `False`,
  `deployment_authority` = `False`,
  `acceptance` = `NOT RUN`
* stack review: `stack_qualified` = `NOT_QUALIFIED`,
  `projection_qualified` = `NOT_QUALIFIED`,
  `consumer_cutover` = `NOT_AUTHORIZED`, `acceptance` =
  `NOT RUN`, `granting` = `[]`
* contract `deployment[]` evidence tokens:
  `['declared', 'declared', 'declared', 'declared', 'declared', 'declared']` - every row
  is `declared`, copied verbatim; `deployment_rows_executed` =
  `0`
* vehicle mode: `0` transitions
  declared in tracked bytes,
  `0` executed

Executed evidence in this directory: **none**. The controlled metrics stay at
`executed_verification_coverage 0/382`, `evidence_integrity 0/382` and
`integration_verification_coverage 0/382` in
`docs/traceability/reports/traceability-metrics.md`, which this tool never writes.

## What the record actually carries for ZARC-SYS-014

* zones and authority boundaries: `7` placed
  components over `6.0.0`, with `ownership` per row from the
  register (`zonal_placement.py:191-195`)
* communication routes and physical I/O:
  `3`
  segments carrying `frame_id`, `payload_bytes`, per-member `start_bit`/`bit_width` and the
  contract range that bounds each value (`automotive_stack.py:244-282`)
* refusals: `3` placement refusal(s),
  `3` stack refusal(s) - recorded, not suppressed
* external reach: `5` row(s)

## Zone vocabulary binding (measured, absences included)

Bound to a placed component: `0` of
`6`. Without one:
`['cabin', 'central', 'front-left', 'front-right', 'rear-left', 'rear-right']`.

| contract zone | ZARC placement | genesis binder | virtual-lab inventory |
| --- | --- | --- | --- |
| `central` | ABSENT NO CORRESPONDENCE IN COMMITTED BYTES | NOT BOUND: the binder names ['hpc'] outside GENESIS_ZONES, which is a compute-node name and not one of the contract's zone literals | BOUND: unique role text only, ECU-HPC-001; no identifier in either side states the equivalence |
| `front-left` | NOT BOUND: legacy_bus_front, zc_front carry a token that front-right, rear-left also claim, so the match is 1-to-many and no zone identity follows | BOUND EXACT LITERAL MEMBER OF GENESIS_ZONES | NOT BOUND: ECU-ZONAL-001/front is also claimed by zone(s) front-right |
| `front-right` | NOT BOUND: legacy_bus_front, zc_front carry a token that front-left, rear-right also claim, so the match is 1-to-many and no zone identity follows | BOUND EXACT LITERAL MEMBER OF GENESIS_ZONES | NOT BOUND: ECU-ZONAL-001/front is also claimed by zone(s) front-left |
| `rear-left` | NOT BOUND: legacy_bus_rear, zc_rear carry a token that front-left, rear-right also claim, so the match is 1-to-many and no zone identity follows | BOUND EXACT LITERAL MEMBER OF GENESIS_ZONES | NOT BOUND: ECU-ZONAL-002/rear is also claimed by zone(s) rear-right |
| `rear-right` | NOT BOUND: legacy_bus_rear, zc_rear carry a token that front-right, rear-left also claim, so the match is 1-to-many and no zone identity follows | BOUND EXACT LITERAL MEMBER OF GENESIS_ZONES | NOT BOUND: ECU-ZONAL-002/rear is also claimed by zone(s) rear-left |
| `cabin` | ABSENT NO CORRESPONDENCE IN COMMITTED BYTES | BOUND EXACT LITERAL MEMBER OF GENESIS_ZONES | ABSENT NO CORRESPONDENCE IN COMMITTED BYTES |

Absences are recorded in `absence_recorded` rather than filled in. A mapping invented here
would turn the demonstration into a fiction.
