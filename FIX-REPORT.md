# FIX-REPORT — lane Z2-integ (ZARC OAIF integration / local exchange / comm simulation / native C)

Branch `fix/zarc-integ-2026-12-29` in `int/ZARC-integ`, base `origin/main` at
`181f1891` (measured `git log --oneline -1` at session start).
Agent-authored; zero reviews; no reviewer or approval recorded or implied.

## Fixed

- [x] **HIGH F1 — inverted CoAP option parity** (`src/engineering/simulation/communication_coap.py:110`).
  Reproduced at this tip: a request carrying `Observe` (option 6) was answered `2.05 Content`, while
  the module's own comment on the following line claims "no observation subscription" — 6 is even, so
  `number not in (11, 17) and number % 2` never fires for it. Measured with
  `python -B -c "...response_bytes(header + b'\\x60\\x5b' + b'observation')[1]..."` → `69`.
  Fix: `DENIED_OPTIONS = frozenset({6})` in the same guard; the documented tolerance of an undeclared
  even *elective* option (Content-Format, asserted by `test_acceptable_content_and_elective_option`)
  is kept, so the change only adds a refusal. Test added:
  `test_observation_subscription_is_refused_not_served`. `tests.simulation.test_communication_coap`:
  13 tests OK.
- [x] **HIGH F3 — SOME/IP negative return codes do not match their labels**
  (`src/engineering/simulation/service_someip.py:43-46`, emitter `:130`, `:132`).
  Reproduced: the emitter sent `code=8` for `WRONG_INTERFACE_VERSION` and `code=9` for
  `MALFORMED_MESSAGE`; the table has 0x06/0x07 there, 0x08 is E_WRONG_MESSAGE_TYPE and 0x09 is
  unassigned. Fix: named constants `E_OK`/`E_WRONG_INTERFACE_VERSION`/`E_MALFORMED_MESSAGE` used on
  both the emit and the correlate side, so the bytes and the labels agree. Tests updated (they had
  pinned the wrong byte: `err[14:] == b'\x81\x08'`) and extended with the cross-pairings that must now
  raise. `tests.simulation.test_service_someip` + `tests.simulation.test_oaif6_someip_diagnostics`:
  9 tests OK.

- [x] **BLOCKER R8 — `resolve_ref` refuses every external `$ref`** (`src/engineering/integration/oaif/validate.py`).
  Reproduced at this tip before fixing: `validate_declaration({…review-payload…}, kind="review_payload")`
  → `STATUS REFUSED`, `ERRORS ["SchemaError: $.document: only local $ref is supported, got 'value.schema.json'"]`.
  The vendored `contract/schemas/review-payload.schema.json` `$ref`s its sibling whole (see its own
  `document.description`). Fix: pinned-corpus document resolution + per-document pointer roots.

## Not reproduced

(none yet)

## Skipped

(none yet)

## PRs

(none yet)
