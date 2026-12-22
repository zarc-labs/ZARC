# DD-005 — Synthetic supplier and recipient scenario

Status: Draft. Fixture: `tests/fixtures/local-engineering/`. This is authored synthetic data, not a real
supplier export and not recipient-accepted evidence.

## 1. Scenario

An OEM integrates a traction inverter, battery pack and vehicle control unit from two
suppliers, Alpha Components (`SUP-ALPHA`) and Beta Systems (`SUP-BETA`). Alpha issues
inventory revision `rev-1`, then `rev-2`, which raises the declared maximum charge
current from 250 A to 275 A. The OEM change board raises `CR-H0-003` to declare that
single change. The recipient (`supplier-export` role) must see the engineering
inventory without the restricted supplier-cost field.

Environment: `WS-H0-SYNTHETIC-001`, configuration `CFG-H0-001`, profiles `H0` and
`P-INTEROP`, requirement set `requirements-v3.0.0`.

## 2. Inventory

Items: `ITM-BAT-001` (battery pack), `ITM-INV-001` (traction inverter),
`ITM-VCU-001` (vehicle control unit).

| Fact (rev-1 ID / rev-2 ID) | Subject / attribute | rev-1 | rev-2 | Notes |
| --- | --- | --- | --- | --- |
| `FACT-BAT-MAXCHG-V1` / `-V2` | `ITM-BAT-001.max_charge_current` | 250 A | 275 A | changed subject |
| `FACT-BAT-USABLE-V1` / `-V2` | `ITM-BAT-001.usable_capacity` | 380 kWh | 380 kWh | derived fact |
| `FACT-BAT-NOMVOLT-V1` / `-V2` | `ITM-BAT-001.nominal_voltage` | 400 V | 400 V | unchanged, optional status `verified` |
| `FACT-INV-EFF-V1` / `-V2` | `ITM-INV-001.peak_efficiency` | 0.97 ratio | 0.97 ratio | unchanged |
| `FACT-VCU-CANFD-V1` / `-V2` | `ITM-VCU-001.can_fd_data_rate` | 5,000,000 bit/s | 5,000,000 bit/s | applicability unresolved |
| `FACT-VCU-COST-V1` / `-V2` | `ITM-VCU-001.supplier_cost` | 412.5 EUR | 412.5 EUR | `restricted`, classified in permissions |
| `FACT-BAT-CALNOTE-V1` / `-V2` | `ITM-BAT-001.calibration_note` | text | text | optional factory note, `verified` |

Fact IDs carry a revision suffix so that identity and revision are separable. The
change-impact comparison uses `(subject_id, attribute)`, not the suffix.

The inventory declares `optional_status`; an `unknown` optional value is reported as a
warning and is never treated as satisfied.

## 3. Requirements and links

| Requirement | Need | Design | Verification | Evidence | Expected classification |
| --- | --- | --- | --- | --- | --- |
| `REQ-CHARGE-001` charging-current limit | `NEED-RANGE-001` | `DES-CHARGE-001` | `VER-CHARGE-001` | `EVD-CHARGE-001` | AFFECTED by the 250→275 A change |
| `REQ-THERM-001` inverter efficiency | `NEED-SAFE-001` | `DES-THERM-001` | `VER-THERM-001` | `EVD-THERM-001` | UNAFFECTED |
| `REQ-COMMS-001` CAN FD rate | `NEED-COMMS-001` | `DES-COMMS-001` | `VER-COMMS-001` | `EVD-COMMS-001` | UNRESOLVED (applicability `UNKNOWN`) |
| `REQ-DIAG-001` diagnostic evidence | `NEED-DIAG-001` | `DES-DIAG-001` | `VER-DIAG-001` | none | UNRESOLVED (no evidence) |

Source evidence states after the change:

| Evidence | State | Reason |
| --- | --- | --- |
| `EVD-CHARGE-001` | INVALIDATED | verifies the changed charge-current fact; source verdict unchanged |
| `EVD-THERM-001` | RETAINED | identity and subject untouched |
| `EVD-COMMS-001` | HELD | applicability unresolved; partial source record |

No recipient acceptance is recorded for any item.

## 4. Separately authored expected inventory (not independently verified)

`tests/fixtures/local-engineering/expected/inventory.json` is a hand-authored oracle. It was written by
enumerating the workspace files and inventory documents directly, not by copying tool
output. It records:

- workspace and configuration identity;
- the active revision;
- each file path and its SHA-256;
- per-revision facts (`item`, `attribute`, typed value, unit, authority, authority
  kind, sensitivity) in a canonical shape.

The inspector compares as sets keyed by identity, so input order does not matter.
If the tool and the oracle disagree, the verdict is `FAIL`; the oracle is not adjusted
to match the tool.

## 5. Negative stimuli (`cases/H0-02.json`)

| Stimulus | Mutation | Expected |
| --- | --- | --- |
| `digest-mismatch` | corrupt one byte in a pinned file | `DIGEST_MISMATCH`, verdict FAIL |
| `missing-required-data` | delete a required field | schema refusal, verdict FAIL |
| `incompatible-schema` | declare schema major 2.0.0 | `SCHEMA_INCOMPATIBLE`, verdict FAIL |
| `conflicting-revision` | give one fact two different values in a revision | `CONFLICTING_REVISION`, verdict FAIL |
| `unknown-optional-value` | set an optional status to `unknown` | warning `UNKNOWN_OPTIONAL_VALUE`, verdict PASS |

Each stimulus runs on a fresh copy; the base fixture is never left modified.

## 6. Change case (`cases/H0-03.json`)

Declared change: `rev-1 → rev-2`, `ITM-BAT-001.max_charge_current` 250 → 275. The case
carries the expected affected, unaffected and unresolved sets, evidence states,
regression selection and acceptance gate.

## 7. Disclosure case (`cases/H0-04.json`)

Protected field: `ITM-VCU-001.supplier_cost`; forbidden value `412.5`.
`internal-review` may see it; `supplier-export` may not. The expected denial reason is
`SENSITIVITY_NOT_PERMITTED`, recorded in the `internal-audit` record without the value.

## 8. Independence and limitations

1. The fixture and oracle share an author. Independence is procedural only.
2. The scenario is deliberately small; it does not test scale, concurrency or real
   format diversity.
3. The recipient role is simulated locally; no external party participated.
4. No hardware, runtime or timing behaviour is represented.
5. Fixture changes require updating the oracle, the case expectations and `DD-006` in
   the same change, with the reason recorded.
