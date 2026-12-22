# Representative semantic allocation review — candidate, not independent

Primary allocations remain the generated register; supporting allocations below
are proposed to prevent cross-cutting acceptance obligations falling between
components. They are not approved trace changes. Each reviewer must check the
complete frozen wording and acceptance criterion, not merely the topic.

| Frozen anchor | Primary / supporting responsibilities | Required architecture or verification closure |
| --- | --- | --- |
| ZARC-RT-010 | CMP-004 / CMP-005, CMP-008, CMP-012, CMP-030 | 10 ms approved physical workload; independently timestamp every release/completion for 24 hours; uncertainty and analysis; no WCET inference. |
| ZARC-RT-011 | CMP-004 / CMP-009, CMP-005, CMP-006, CMP-012, CMP-030 | Exact UART start bit and declared stop boundary, classify every request, ring high-water and uncertainty, no missed deadline. |
| ZARC-RT-012 | CMP-005 / CMP-004, CMP-007, CMP-008, CMP-030 | Separately account RAM/flash, reserved areas, allocated stack/pool and high-water; admission must enforce declared headroom. |
| ZARC-CON-001 | CMP-002 / CMP-001, CMP-006, CMP-009, CMP-027 | Registry defines all semantic fields including unit, role and physical effect; generated golden fixtures and no raw authority. |
| ZARC-CON-023 | CMP-002 / CMP-001, CMP-009, CMP-027 | Size/count/depth bounds prior to allocation, maximum and one-over cases, mandatory-field handling and no state mutation. |
| ZARC-ENG-012 | CMP-020 / CMP-014, CMP-030, CMP-012, CMP-013 | Preapproved per-behavior correlation tolerances, paired instrumented physical evidence and uncertainty. |
| ZARC-ENG-013 | CMP-020 / CMP-014, CMP-004, CMP-012 | One logical time authority, reset, grant completion, ordering and unavailable states; clock-only probe is partial. |
| ZARC-VER-014 | CMP-020 / CMP-014, CMP-027, CMP-013 | Versioned co-simulation contract and independent benign peer with declared tolerance. |
| ZARC-ADOPT-052 | CMP-020 / CMP-014, CMP-030, CMP-027 | Versioned logical stimuli, fixture calibration, exact target identity, independent runner and second physical bench where selected. |
| ZARC-HOST-011 | CMP-019 / CMP-004, CMP-006, CMP-016 | Actual VM/device allocation, reset/failure domains, substantiated isolation; logical simulation is insufficient. |
| ZARC-ASR-005 | CMP-016 / CMP-030, CMP-017, CMP-018, CMP-012 | Provisioning, replacement, rotation, revocation and duplicate-identity refusal; approved providers and hardware-backed storage where allocated. |
| ZARC-ADOPT-054 | CMP-022 / CMP-023, CMP-004, CMP-006, CMP-015 | No direct authority; AI-disabled, unavailable, expiry, overload and restart tests; preserve independent deterministic budgets. |
| ZARC-EVD-002 | CMP-013 / CMP-012, CMP-025, CMP-028 | Separate organizations, authorized exchange, exact validity and invalidation, recipient decision separate from source result. |
| ZARC-R3-GV-04 | CMP-028 / CMP-024, CMP-029 | Dated corroboration with independent stakeholder; legal permission and geographical gaps, not code execution. |
| ZARC-EVD-003 | CMP-012 / CMP-015, CMP-016, CMP-013, CMP-028 | Separate selectable domain packs, allocated safety case/TARA and shared evidence with separate conclusions, independent assessor. |

No semantic closure is claimed for the remaining rows. The generated independent
review pack remains the complete worklist. Each clause must be judged separately;
parent allocation inheritance is a structural convenience, not acceptance.
