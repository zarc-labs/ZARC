<!-- SPDX-License-Identifier: Apache-2.0 -->
# Programme B track B05 report — automotive network communication

Branch: `prog-b/b05-automotive-networking` (base `origin/main` 8101c5bd).
Ownership declaration: `docs/governance/prog-b/b05-ownership.json`.

## Controlled-requirement-selected protocol scope

Scope was extracted from the READ-ONLY controlled register
(`docs/requirements/5.0.0/requirements.csv`, `Applicability` SELECTED tokens;
cross-checked against `needs.csv`, `clauses.csv`, `vocabulary.csv`). The
track mandate names many protocols, but the controlled register does not
select all of them:

| Protocol | Controlled selection | Evidence |
| --- | --- | --- |
| CAN / CAN FD | SELECTED:CAN | ZARC-ADOPT-011 (admitted physical CAN/CAN FD profiles) |
| ISO-TP | SELECTED:CAN_DIAGNOSTICS | ZARC-CON-019 |
| DoIP | SELECTED:DOIP | ZARC-CON-020 |
| SOME/IP discovery | SELECTED:SOME_IP | ZARC-CON-021 |
| SOME/IP host binding | SELECTED:SOME_IP_HOST | ZARC-HOST-006 |
| Automotive Ethernet | SELECTED:ETHERNET | ZARC-NET-001, ZARC-ADOPT-013 |
| TSN | SELECTED:TSN | ZARC-ADOPT-015 (implies ETHERNET + TIME_SYNC) |
| LIN | SELECTED:LIN | ZARC-ADOPT-012 |
| FlexRay (ADVANCED_NETWORK) | SELECTED:ADVANCED_NETWORK | ZARC-NET-005 selects "CAN XL **or** FlexRay"; FlexRay is the realized binding |
| Cyclic signals | SELECTED:CYCLIC_SIGNALS | ZARC-CON-030 |
| Network management | SELECTED:NETWORK_MANAGEMENT | ZARC-SVC-019 |
| Time sync | SELECTED:TIME_SYNC | ZARC-ADOPT-014 |
| Redundant network | SELECTED:REDUNDANT_NETWORK | ZARC-NET-010 |
| CAN XL | not separately selected | ZARC-NET-005 offers CAN XL *or* FlexRay; FlexRay carries the realized binding |
| J1939 / ISOBUS | not selected | ZARC-ADOPT-021 is "Explicit selection required"; no selection recorded |
| CANopen | not selected | ZARC-CON-027 names it only as an example under "Explicit selection required" |
| DDS | not selected | no SELECTED:DDS token or requirement in the register |

No protocol outside this selection was implemented.

## Per-protocol virtual realization state

| Protocol | State | Virtual realization (before / completed now) |
| --- | --- | --- |
| ISO-TP (ISO 15765-2) | completed now | `src/runtime/core/src/isotp.c` already existed with CTest `contract_path` coverage. Fixed a genuine segmentation defect (below) and added native ctypes profile regressions `tests/test_b05_iso_tp.py` (18 tests) cross-checked against an independent Python framing model and golden vectors for classic (8-byte) and FD (64-byte) frames. |
| Cyclic signal exchange | completed now | `cyclic_exchange.c` existed with CTest coverage; added `tests/test_b05_cyclic_exchange.py` (7 tests): period/deadline accounting, missed-window saturation behaviour, HOLD vs UNAVAILABLE stale policy, ambiguous-interval refusal. |
| SOME/IP discovery | completed now | `someip_service.c` existed with CTest coverage; added `tests/test_b05_someip_discovery.py` (9 tests): versioned instances, TTL windows, stop-offer/re-offer restart behaviour restoring unexpired subscriptions, expiry accounting, capacity bounds. |
| LIN schedule | completed now | `lin_schedule.c` existed with CTest coverage; added `tests/test_b05_lin_schedule.py` (9 tests): role/baud admission, commander-owned tables, frame-for-frame responder adoption, timeout supervision, sleep/wake lifecycle. |
| DoIP | implemented already | `doip.c` + CTest `doip` + Python kernel/fixture tests (`tests/simulation/test_diagnostic_doip.py`, engineering `diagnostic_doip`). No gap found in the admitted virtual state machine; not duplicated in B05 Python tests. |
| CAN / CAN FD | implemented already (virtual) | `src/runtime/core/bindings/canfd` receiver link + CTest `test_canfd_link`; Python kernel-vcan experiments in engineering (B07/B02-adjacent, read-only here). Physical CAN/CAN FD peer evidence (ZARC-ADOPT-011 acceptance) is **NOT RUN** and stays deferred to physical evidence by requirement design. |
| FlexRay | implemented already | `simulation/providers/flexray` (SIL Kit event-injection fixture with an explicit non-conformance scope block), `bindings/flexray/observer.hpp`, `tests/simulation/test_communication_flexray.py`. Audit found no gap inside B05 ownership; the provider models observer behaviour, not protocol timing, as it documents. |
| Automotive Ethernet | implemented already (virtual) | transport/zonal contract modules (`transport_profile.c`, `zonal_traffic.c`, `routing_map.c`, `session_reset.c`) with CTest coverage; TSN policy gate in engineering `tsn_linux.py` with `tests/simulation/test_tsn_gate.py`, `test_tsn_linux.py`. PHY/electrical evidence (ZARC-ADOPT-013) is **NOT RUN**, deferred. |
| TSN | implemented already (policy level) | Selected under ZARC-ADOPT-015; realized in the engineering simulation layer outside B05 ownership. Switch/offload and competing-traffic HIL evidence stays deferred. |
| Network management, time sync, redundant network, routing, session reset | implemented already | `network_management.c`, `time_sync.c`, `zonal_traffic.c`, `routing_map.c`, `session_reset.c`, each with dedicated CTest targets. |
| CAN XL | missing-deferred | ZARC-NET-005 selects "CAN XL or FlexRay"; FlexRay is the realized advanced-network binding with provider and observer fixtures. A separate CAN XL realization is not required by the controlled register and would add unselected scope. |
| J1939, ISOBUS | missing-deferred | Only referenced by ZARC-ADOPT-021 under "Explicit selection required"; no selection exists in the controlled register. Implementing them would violate the track mandate ("do not implement protocols the controlled requirements do not select"). |
| CANopen | missing-deferred | Named only as an example in ZARC-CON-027 ("for example an allocated CANopen ..."), itself under "Explicit selection required". No allocation recorded. |
| DDS | missing-deferred | Not present as a selected protocol anywhere in the controlled register. |

## Defect fixed in the admitted ISO-TP candidate

`zarc_isotp_send_begin` unconditionally armed flow-control waiting after a
first frame, even when the first frame already carried the whole payload
(the CAN FD case: 8..62-byte payloads on a 64-byte frame). A compliant ISO
15765-2 peer sends no flow control for such a first frame, so the sender
stalled until its N-BS timeout latched, and a peer that did answer produced
a spurious empty consecutive frame. The sender now completes the transmission
when the first frame covers the payload
(`src/runtime/core/src/isotp.c`, documented in `isotp.h`). The existing C
regression `test_contract_path` (classic-frame cases only) was rebuilt and
re-run: `ZARC-CONTRACT PASS`. New native tests pin the corrected behaviour
for both frame widths.

## Files changed

- `src/runtime/core/src/isotp.c` — first-frame-complete fix (owned protocol module).
- `src/runtime/core/include/zarc/isotp.h` — contract comment documenting the fix.
- `tests/b05_native_harness.py` — shared ctypes compile/bind harness (follows the `tests/simulation/test_native_e2e.py` precedent).
- `tests/test_b05_iso_tp.py`, `tests/test_b05_cyclic_exchange.py`, `tests/test_b05_someip_discovery.py`, `tests/test_b05_lin_schedule.py` — 43 native profile regressions.
- `docs/governance/prog-b/b05-ownership.json`, `docs/governance/prog-b/b05-track-report.md`.

No files outside the declared ownership were touched.

## Test evidence

- New B05 native regressions: 43 passed (`python -m pytest tests/test_b05_*.py -q`).
- Apache policy + architecture gates: 30 passed, 29 subtests passed.
- Native C regressions rebuilt with `-std=c11 -Wall -Wextra -Werror -pedantic`
  and re-run after the ISO-TP fix, all PASS: `contract_path`, `doip`,
  `someip_service`, `lin_schedule`, `network_management`,
  `transport_profile`, `zonal_traffic`, `time_sync`, `routing_map`,
  `session_reset`.
- Full suite: `python -m pytest tests -q` was attempted but exceeds the
  10-minute reporting budget on this host (still running after ~25 minutes
  due to heavy simulation tests) and was stopped. The executed subset is
  reported above. `tests/test_tooling_layout.py` (3 tests) fails identically
  on pristine `main` 8101c5bd — pre-existing, not B05-related; the remaining
  layout/packaging/inventory gates run here passed (51 passed).

## Honesty statements

- No fabricated protocol conformance: the native modules are candidate
  contract state machines; tests pin repo-internal framing and policy
  behaviour, not ISO/SAE conformance certificates.
- Physical bus validation (CAN/CAN FD, LIN, Ethernet PHY, TSN
  switch/offload, FlexRay timing, DoIP TCP peer) is **NOT RUN** and stays
  deferred to the physical/HIL evidence each requirement governs separately.
- No certification claims are made.

## Integration items

1. The `isotp.c` first-frame-complete fix changes native sender behaviour
   only for payloads fully carried by one first frame on wide frames; the
   engineering-side ISO-TP fixture uses the Linux kernel `AF_CAN`/`CAN_ISOTP`
   stack and is unaffected. Reviewers merging native CTest jobs should see
   `contract_path` pass unchanged.
2. `tests/b05_native_harness.py` skips nothing: it raises if no C compiler
   exists. CI jobs without a compiler would error rather than skip; if a
   compiler-less runner exists, convert `load_protocol_module` to a
   `skipTest` path (B07 owns runner selection).
3. CAN XL remains unselected. If a future register revision selects it
   (ZARC-NET-005 alternative), a new realization and ownership declaration
   would be required; none was invented here.