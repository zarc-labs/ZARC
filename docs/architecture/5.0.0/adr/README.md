# Architecture decision records

Status: all ADRs are **Accepted (draft architecture)** pending the review in `../review-record.md`. No decision is approved.

The [confirmed owner decisions](../owner-decisions.json) are mapped to all 20 ADRs; detailed verification, applicable profile admission and formal independent review remain separate. The native Zephyr reference decision is not an exclusive OS mandate.

| ADR | Decision | Primary requirements | Alternatives rejected |
| --- | --- | --- | --- |
| [ADR-0001](ADR-0001-requirements-first-allocation.md) | Requirements-first baseline and explicit allocation | R3-GV-05/06/07, VER-001/008/021 | hand-written trace, partial allocation |
| [ADR-0002](ADR-0002-zephyr-real-time-core.md) | Native Zephyr real-time core with explicit budgets | RT-001/004/010/012/013/034, SYS-001 | Linux-first, host-dependent, simulation-only timing |
| [ADR-0003](ADR-0003-typed-contracts.md) | Typed contracts separated from transport bindings | CON-001/003/010/018/022/031, TEC-001 | vendor IDL, middleware-as-contract, hand serialisation |
| [ADR-0004](ADR-0004-service-lifecycle.md) | Lifecycle manager with declared transition semantics | SVC-001/002/003/011/013 | thread-only composition, systemd-like init, app-managed ordering |
| [ADR-0005](ADR-0005-resource-ownership.md) | Single resource ownership registry | SYS-002/003/007/018, RT-006/023 | OS locks only, tool-time only, distributed negotiation |
| [ADR-0006](ADR-0006-manifest-composition.md) | Manifest-driven, fail-closed composition | PL-001/003/005/009/024, ENG-032 | free-form build vars, per-tool manifests, runtime discovery |
| [ADR-0007](ADR-0007-transport-bindings.md) | Transport bindings as selectable adapters | CON-010/013/014/018/021, NET-001/005/011 | single middleware, contract per transport, gateway-only |
| [ADR-0008](ADR-0008-evidence-verification.md) | Attributable evidence with independent verification | VER-001/003/004/006/008/009/022, EVD-002/003 | signed summaries, hosted evidence service, database evidence |
| [ADR-0009](ADR-0009-simulation-evidence.md) | Simulation as distinct, first-class evidence environment | VER-005/014, ENG-010..014, ADOPT-047/052 | simulation-only, separate suites, vendor-locked vECU |
| [ADR-0010](ADR-0010-safety-concept.md) | Allocated safety mechanisms, no certification claim | SAF-001, ASR-001/002/009/010/012/013/028 | reference ASIL claim, app-only safety, vehicle-level scope |
| [ADR-0011](ADR-0011-security-concept.md) | Provider-backed security, fail-closed, no compliance claim | SEC-001, ASR-003/004/005/011/014/026/029 | in-house crypto, optional auth, bundled compliance claim |
| [ADR-0012](ADR-0012-update-diagnostics.md) | Optional update, integrity and diagnostics services | ASR-006/007/017/019/030, CON-019/020, SVC-016/025 | update in core, per-service diagnostics, A/B-only |
| [ADR-0013](ADR-0013-host-hypervisor.md) | Host/HPC/hypervisor as optional profile | HOST-001/007/011/013, TEC-010 | host-dependent, assumed isolation, direct guest access |
| [ADR-0014](ADR-0014-ai-boundary.md) | AI proposals only, policy-gated, traceable | ADP-001, ASR-005, ADOPT-054/056/059/061/068/070 | direct AI control, online learning, AI acceptance |
| [ADR-0015](ADR-0015-engineering-exchange.md) | Read-only adapters and signed exchange packages | ENG-001/002/006/009/017, R3-AD-01/03/04 | hosted hub, forced migration, loose exports |
| [ADR-0016](ADR-0016-governance-records.md) | Machine-checked governance records in-repo | R3-GV-04..07, GOV-001, VER-021/022 | external document management, wiki-only, CI-as-approval |
| [ADR-0017](ADR-0017-provenance-licensing.md) | Provenance and licence register | SUP-001/003/011/018, VER-003, R3-SU-02 | build-SBOM only, per-supplier registers, deferred provenance |
| [ADR-0018](ADR-0018-specification-tooling.md) | Generated specification, catalog and SDK tooling | PRF-001/002/003, STD-012/036, DX-001/002 | hand-maintained docs, doc-only profiles, hosted docs |
| [ADR-0019](ADR-0019-conformance-kit.md) | Conformance kit separated from evidence verification | EVD-001, VER-021, R3-VE-04, STD-036/038/039 | bundled verifier, hosted test service, checklist-only |
| [ADR-0020](ADR-0020-profile-variability.md) | Profile variability by configuration, not forks | PRF-001, PL-001/003, ADOPT-022/045/053 | per-profile forks, unmanifested conditionals, maximal image |
