# Engineering consistency corrective increment

Reviewed baseline: 1ed1d9729a3d72ce1340e0debc6a090b1e182d86. Acceptance NOT RUN.

- CON-AUD-001: examined all 34 catalog anchors outside primary allocation. Removed two unrelated contract schema publication anchors (ZARC-CON-002 is independent link state and ZARC-TEC-002 is programme alternatives evaluation); replaced them with primary schema publication allocations ZARC-PL-011 and ZARC-PL-018. Removed ZARC-OUT-004 from exchange package anchors because physical timing and autonomous behavior are programme outcomes, and replaced it with primary exchange allocation ZARC-ENG-006. The remaining 31 cross-cutting anchors have individual rationales in interface-anchor-reconciliation.json. The primary architecture allocations are unchanged. The assessment generator checks exact reconciliation coverage; this is candidate engineering disposition, not independent review.
- CON-AUD-002: assessment schema version 2 compares exact row allocation snapshots, including scope, gate, component, interfaces, ADRs, parent and verification strategy. All 15 existing partial records are migrated using the audited allocation at the reviewed baseline, without changing original source review base.
- CON-AUD-003: DD-002 and ICD-H0-02 match the existing ValidationResult JSON. Golden shape regression added; runtime API unchanged.
- CON-AUD-004: ICD-H0 compatibility explicitly describes exact version refusal and future compatibility decision; minor and patch refusal regression added.
- CON-AUD-005/006: 28 detailed ICDs and 30 detailed component designs remain incomplete; generated worklists and boundary reviews are inputs, not closure.
- CON-AUD-007/008/009: runtime capacity/authority, interchangeable simulator execution/live observation and selected diagnostic protocol gaps remain implementation work. Do not convert partial capability into a completed claim.
- CON-AUD-010: active requirements and architecture draft approval and independent acceptance remain separate gates.

No normative requirement or primary allocation is modified. Candidate corrections require exact-revision CI.
