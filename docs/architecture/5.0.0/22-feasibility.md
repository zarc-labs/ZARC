# ARC-022 - Technical feasibility assessment

Status: draft. Evidence date: 2026-12-04.

## 1. Scope

This chapter assesses whether the architecture can be realised, and records the limited, isolated experiments permitted in this phase. The original feasibility assessment was prepared before development experiments. The addendum below distinguishes subsequent candidate execution from production acceptance. "Demonstrated" below means an experiment ran in this repository; "assessed" means an argument without execution; "not tested" means no evidence exists.

## 2. Experiment log

| ID | Experiment | Command / method | Result | Evidence |
| --- | --- | --- | --- | --- |
| FE-001 | Previous requirements release integrity and approval verification | `python docs/verify_requirements_5.py --require-approved` | PASS; 380 requirements, 46 clauses, 267 historical dispositions; DOCX and hashes match; approval APPROVED; acceptance NOT RUN. Runtime 0.676 s. | Command output recorded in PR; verifier exit 0 |
| FE-002 | Deterministic requirement allocation over the full corpus | `python -m engineering.tooling.architecture.gen_architecture_traceability --check` | PASS; 380/380 requirements and 46/46 clauses allocated, zero unallocated; runtime 0.24 s. | traceability-report.md; exit 0 |
| FE-003 | Diagram toolchain availability | `npm install --prefix build/mermaid @mermaid-js/mermaid-cli` | Exit 0; CLI present, browser download path noted as an environment dependency | build/mermaid (untracked tooling) |

FE-001 and FE-002 demonstrate that the evidence and traceability approach scales to the full requirement corpus on ordinary hardware. They do not demonstrate product runtime behaviour.

## 3. Feasibility by architectural concern

| Concern | Assessment | Basis | Status |
| --- | --- | --- | --- |
| Minimal core on a single MCU | Feasible: Zephyr provides kernel, drivers and MPU support; profile composition keeps non-core code out of the image (ZARC-PRF-002) | Architecture analysis; upstream capability | Assessed, not built |
| 10 ms G1 deadline and 100 ms UART admission | Plausible on Cortex-M class silicon with static allocation; must be measured on the reference board under interference | ZARC-RT-010/011 requirements; no measurement yet | Not tested |
| 20 percent headroom and 80 percent queue targets | Achievable with explicit budgets and admission; depends on final feature selection | ZARC-RT-012/013 | Not tested |
| Contract runtime and generated mappings | Demonstrated in analogue by the traceability generator; runtime codec cost remains to be measured | FE-002; ZARC-CON-022/023 | Partially assessed |
| Evidence verification independent of producer | Feasible: records are self-describing and hashable; verifier is a separate process | Baseline verifier exists for requirements (FE-001) | Assessed |
| SIL with deterministic replay | Feasible with Renode/SIL Kit/QEMU as providers behind INT-016; determinism depends on controlled time and seed | ZARC-ADOPT-047; tool licences verified (ARC-016) | Assessed |
| Twin/telemetry export | Feasible as an outbound-only contract with provenance; no inbound authority | ZARC-ADOPT-019/046, ZARC-HOST-014 | Assessed |
| AI proposal gate | Feasible: proposal + deterministic gate + deterministic control path; no runtime dependency on inference | ZARC-ADOPT-054 | Assessed |
| Multi-vendor portability | Feasible in principle; requires reference ports on two silicon families (ZARC-PL-006) | Not attempted | Not tested |
| Safety profile | Mechanisms exist; certification outcome depends on product programme | ZARC-SAF-001 | Assessed, no claim |

## 4. Principal feasibility risks

1. **Timing under interference.** Meeting 10 ms with DMA, cache and flash contention is the classic failure mode. Mitigation: interference analysis (ZARC-RT-009), budget admission, measurement on target before any claim.
2. **Codec and contract overhead.** Generated codecs and validation can consume more CPU than expected on small MCUs. Mitigation: bounded decoder (ZARC-CON-023), profiling (ZARC-RT-033), minimal core profile.
3. **Simulation fidelity.** Building a credible virtual-to-physical correlation programme is expensive. Mitigation: start with one behaviour, predefine tolerances (ZARC-ENG-012).
4. **Tool licensing.** Renode, SIL Kit and CARLA licences are workable, but CARLA's Unreal dependency and ASAM/AUTOSAR document access need commercial review before commitments.
5. **Evidence culture.** Independent acceptance requires named reviewers and independence declarations; this is organisational, not technical.

## 5. What would falsify the approach

- A target class where the minimal core cannot meet its deadline with any profile selection.
- A contract-binding overhead that consumes the entire timing budget on the smallest admitted MCU.
- An inability to verify evidence independently without private tooling (would violate ZARC-EVD-001).

None of these has been observed; none has been excluded by measurement either. They are tracked in ARC-023.

## 6. Phase boundary

This assessment authorises no implementation. The next permitted step after architecture approval is a bounded lab experiment on one reference board covering FE-004 (boot and deadline measurement), FE-005 (contract round-trip and codec cost), FE-006 (evidence record and verifier), each with recorded configuration and raw observations.

## 7. Development feasibility addendum — 2026-12-05

The following CI results were checked directly. Each is scoped to the executed revision; successful results are not a physical or independent acceptance decision. Runs on unmerged branches are explicitly development candidates.

| Experiment | Executed result | Boundary |
| --- | --- | --- |
| Renode peripheral matrix | [47452609513](https://github.com/zarc-labs/ZARC/actions/runs/47452609513): 16/16 jobs successful; merged via PR 323 | SIL models, not electrical or physical timing evidence |
| Four-node vehicle baseline, revision and offline exchange | [47454509592](https://github.com/zarc-labs/ZARC/actions/runs/47454509592): four jobs successful; merged via PR 325 | Native SIL and synthetic H0 envelope; no independent recipient |
| Portable QEMU, SIL Kit grants and VSS mapping | [47454509601](https://github.com/zarc-labs/ZARC/actions/runs/47454509601): three jobs successful; merged via PR 325 | Shared logical functions, coordinated time and one simulated command projection |
| Native typed core | [47455655554](https://github.com/zarc-labs/ZARC/actions/runs/47455655554): host and H743ZI SIL successful; PR 326 | Fixed candidate codec, logical resource ownership; not approved ICD or full lifecycle |
| Engineering services | [47455884209](https://github.com/zarc-labs/ZARC/actions/runs/47455884209): four host jobs successful; PR 327 | Composition, planning, policy and recovery models; not production control |
| Native CAN FD request/response | [47456699601](https://github.com/zarc-labs/ZARC/actions/runs/47456699601): binding job successful; PR 330 | Isolated eight-case fixture; fixture principal, not authenticated production identity |
| Cross-provider clock | [47457356697](https://github.com/zarc-labs/ZARC/actions/runs/47457356697): clock job successful; PR 329 | Bounded virtual time-only experiment, not synchronized data exchange |
| Four-ECU telemetry | [47456917805](https://github.com/zarc-labs/ZARC/actions/runs/47456917805): four jobs successful; PR 331 | Read-only native UART/SSE observation, not physical state |
| Detached signature and update admission | [47457278376](https://github.com/zarc-labs/ZARC/actions/runs/47457278376): signature job successful; PR 332 | Ephemeral keys, candidate state model, no production PKI or flash recovery |

The original physical FE-004..006 gate is not closed by these experiments. Physical G1 workload, 24-hour observations, exact UART ingress/response instrumentation, system-wide headroom, second-silicon portability, safety/security qualification and H1 recipient acceptance remain outstanding.

Historical external-alignment checkpoint: earlier native variant artifact collection failures are not successful exchange evidence. The later scoped runs listed above must be evaluated on their own recorded revisions. No physical timing, synchronized cross-provider data exchange or independent H1 acceptance is established by these development experiments.

## 8. Integrated repository verification checkpoint

The active terminology revision was integrated at `7a36ea1d758d4d4bc97c563199016c3dfad64fb7` (PR #347). All 36 checks on the final PR revision `a905d705922db98e164b89985acc764c3d49b0bd` passed, including Renode peripheral, engineering services, signature, host, review-register and CodeQL jobs. The main revision passed all ten reported checks, including the [requirements portal deployment](https://github.com/zarc-labs/ZARC/actions/runs/47517556162). The [terminology audit](https://github.com/zarc-labs/ZARC/actions/runs/47517556031) scanned all 404 tracked files and 39,791 extracted lines with zero prohibited or unresolved mapped phrases, zero naming violations and zero extraction errors; 3,376 context-sensitive word matches were reported, not independently reviewed. The revised 380 requirements and 46 clauses have matching publication hashes and pending approval, not product acceptance. Prototype status correction #346 subsequently passed its eight reported checks and merged at `e324f3d6534ba5f63bdec465281462cce9a107a8`. These results do not replace FE-004..006 physical measurements or an independent review of the final architecture candidate.
