# Programme B (B02): Typed data and interface contracts — track report

- Branch: `prog-b/b02-typed-contracts`
- Base commit: `8101c5bd` (origin/main)
- Ownership declaration: `docs/governance/prog-b/B02-ownership.json` (committed `e33791c3`)

## 1. Audit of existing coverage

B02 functionality was audited against `docs/requirements/5.0.0/` (read-only).
Finding: the typed-signal / identity / schema / serialization / conversion /
clock-domain / quality / compatibility machinery required by B02 already
exists and is covered by:

- Python: `tests/simulation/test_typed_observation.py`,
  `test_observation_native.py`, `test_observation_receiver.py`,
  `test_observation_schema_export.py`, `test_signal_conversion.py`,
  `test_transport_freshness.py`, `test_cyclic_signal.py`,
  `tests/platform/test_native_conversion_arithmetic.py`,
  `test_native_conversion_mapping.py`,
  `tests/engineering_services/test_component_contract.py`,
  `test_observation_catalog.py`.
- Native (ctest-only): `src/runtime/core/tests/test_contract_semantics.c`,
  `test_domain_compat.c`, `test_interop_profile.c`, `test_cbor_schema.h`,
  `test_native_observation.c`.

Two genuine gaps were found:

1. The four B02-owned C modules (`cbor_schema.c`, `contract_semantics.c`,
   `domain_compat.c`, `interop_profile.c`) were verified only under ctest,
   never in the primary pytest gate, so a regression there would not fail the
   main verification job on hosts without ctest.
2. No cross-language golden-vector comparison existed: the Python CBOR
   encoder (`src/engineering/simulation/typed_observation.py`) and the C
   schema validator (`src/runtime/core/src/cbor_schema.c`) were each tested
   only against their own language's fixtures.

## 2. Implemented (this track)

New file: `tests/test_b02_native_contract_gate.py`

- `OwnedModuleNativeTests` — compiles and runs the four owned C modules'
  native test drivers (`-std=c11 -Wall -Wextra -Werror -pedantic`) inside the
  pytest gate, asserting exit status and PASS marker for each.
- `CborGoldenVectorOracleTests` — cross-language CBOR golden-vector oracle:
  - Golden frames built in Python (canonical field order, minimal heads)
    covering boundary records (signed 32-bit extremes, quality 0–2, all
    origins, bounds), integer-bound violations (epoch = 0, quality = 3,
    version ≠ 1, value = ±2^31), truncations, and structural violations
    (wrong map count, unknown key, duplicate key, reversed order, wrong
    type, non-minimal head, trailing byte).
  - The C oracle driver (`zarc_cbor_validate_detailed` against a schema
    mirroring the generated observation contract) emits a verdict per frame;
    the test asserts the C verdict, the expected acceptance class, and the
    independent Python decoder (`typed_observation.decode`) all agree on
    every frame in both directions.
  - Round-trip serialization for the boundary records is asserted through
    the Python encoder/decoder pair.
  - Schema self-check: a malformed embedded schema would return
    SCHEMA_INVALID for every frame; the first canonical frame must return
    VALID, so the schema is proven, not assumed.

Implementation note (honesty): the oracle driver must force binary stdio on
Windows (`_setmode(_O_BINARY)`); MSVCRT text-mode stdin treats byte `0x1A`
(SUB) as end-of-input, which silently truncated any frame whose big-endian
length header ends in `0x1A` (e.g. 26-byte frames). This mirrors the
warning already documented in `simulation/typed-observation-native/README.md`.

## 3. Requirement coverage state

All states below are audit states of the existing corpus unless marked.
Trace status in `docs/requirements/5.0.0/trace.csv` remains "NOT RUN" —
updating it is outside B02 ownership.

| Requirement | Subject | State |
|---|---|---|
| ZARC-SYS-017 | typed ports / typed signals | pre-existing (typed_observation suite) |
| ZARC-SVC-021 | signal conversion | pre-existing (test_signal_conversion.py) |
| ZARC-RT-025 | numeric golden vectors | pre-existing (tests/platform native conversion suites) |
| ZARC-CON-009 | quality / boot epoch / generation | pre-existing + B02 golden frames for bounds |
| ZARC-CON-014 | transport freshness / clock-domain identity | pre-existing (test_transport_freshness.py) |
| ZARC-CON-023 | decoder limits | pre-existing; extended by B02 oracle (depth/size limits enforced) |
| ZARC-CON-001 / ZARC-CON-003 | external operation contract / version pairs | pre-existing (component_contract tests) |
| ZARC-INT-001 / ZARC-ADOPT-021 | interop binding | pre-existing; B02 adds pytest-gate coverage for interop_profile.c |
| ZARC-NET-003 | cross-domain ownership | pre-existing (domain_compat native + gate) |
| ZARC-TEC-013 | ordered sample streams | pre-existing (cyclic signal + canonical ordering frames) |
| ZARC-R3-CO-01 / ZARC-R3-CO-02 | published contract/version pairs | pre-existing (observation_schema_export) |
| ZARC-CON-033 | OAIF-compatible representations | pre-existing (CBOR/protobuf/JSON bindings) |
| ZARC-SYS-004 | measured value / validity | pre-existing |
| ZARC-SVC-008 | diagnostic record identity | pre-existing (contract_semantics native + gate) |

Nothing in B02 was found to be "missing implementation"; the deliverable is
verification closure (gaps 1 and 2 above), per the mandate's verification
list (golden vectors, cross-language comparisons, boundary tests, round-trip
serialization, independent consumer implementations).

## 4. Files changed

- `docs/governance/prog-b/B02-ownership.json` (new, `e33791c3`)
- `tests/test_b02_native_contract_gate.py` (new)
- `docs/governance/prog-b/B02-track-report.md` (this file)

No parity-locked file, no prohibited path, no workflow, no license file was
touched.

## 5. Parity confirmation

Recomputed SHA-256 for all 16 files pinned in
`ZARC-Studio/contracts/integrity.json` (2026-12-16, worktree at
`e33791c3` + working changes): 16/16 byte-identical between this worktree
and the Studio vendored copy `contracts/zarc-interfaces/`, and all match the
pinned digests. `interfaces/schemas/coverage-manifest.json` is itself one of
the 16 pinned files, so despite being listed as editable in the track brief,
B02 leaves it untouched (recorded in the ownership JSON). No new schema file
was required.

## 6. Test evidence

- `tests/test_b02_native_contract_gate.py`: 7 passed (4 native module tests +
  3 oracle tests), Python 3.14.10, host compiler mingw-w64 gcc.
- Targeted gate run (apache policy + reuse + interfaces package + engineering
  services + B02): 191 passed, 14 skipped, 230 subtests passed.
- Native ctest (`src/runtime/core`): 3/3 passed.
- Full suite `python -m pytest tests -q` (deselecting the B02 gate file, which
  was run separately above): 2 failed, 2604 passed, 134 skipped, 7 deselected,
  2601 subtests passed in 10m28s. The 2 failures are both in
  `tests/test_tooling_layout.py` (`test_inventory`,
  `test_no_legacy_imports_or_script_references`, asserting a `tools/`
  directory must not exist) and were verified to fail identically at the base
  commit `8101c5bd` in a clean worktree — pre-existing on main, unrelated to
  B02, and `tools/` / that test are outside B02 ownership.
- Cross-language runs that could not be executed on this host (e.g. other
  toolchains/OS) are NOT RUN; no certification or acceptance claims are made.

## 7. Integration items

1. The four owned C modules now run in the pytest gate only when a host C
   compiler is present; CI jobs without a compiler skip them (ctest in
   `native-review.yml` remains the compiler-independent gate). No workflow
   change was permitted for this track.
2. The oracle schema duplicates the generated observation contract bounds in
   test-local C; if the generated contract schema changes, the oracle schema
   in `tests/test_b02_native_contract_gate.py` must be updated in tandem.
3. Traceability ("NOT RUN" → executed evidence) updates for the requirement
   IDs in section 3 belong to the traceability owner, not B02.