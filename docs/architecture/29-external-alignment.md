# External alignment annex

Status: draft architecture, ARC-029. Alignment assessment only; not a certification,
not independent review and not product acceptance.

## Purpose and method

This annex records how the 3.0.0-draft.1 architecture relates to three public,
non-normative descriptions of software-defined and AI-defined vehicles:

- PiEV, *The Ultimate Guide to Software-Defined Vehicles* (SDV stack framing).
- Jayan John, LinkedIn article on AI-defined vehicles (zonal E/E, abstraction,
  cloud, security and heterogeneous compute).
- Automotive Manufacturing Solutions partner content attributed to Bosch
  (SDV.Features, SDV.OS and SDV.Suite; industrialization and cost emphasis).

The sources describe industry direction, not requirements on ZARC. They were read
at the 2026-12-05 evidence cut-off. The assessment paraphrases them; it does not
reproduce their text, adopt their claims or treat them as authorities. ZARC
requirements remain the active SRS and the architecture remains
`3.0.0-draft.1`.

Verdicts used below:

| Verdict | Meaning |
| --- | --- |
| Aligned | ZARC already provides an allocated architecture position. |
| Partial | ZARC provides part of the concept; a named gap or boundary remains. |
| By design | ZARC deliberately differs; the difference is recorded with rationale. |
| Out of scope | The source concept lies outside the platform boundary. |

## SDV stack mapping

The PiEV guide describes an SDV as a layered stack from vehicle hardware and
zonal E/E through a vehicle OS, middleware, application/services and cloud
lifecycle. The mapping is structural; layer names in the source do not create
ZARC components.

| Source layer | ZARC position | Verdict | Anchor |
| --- | --- | --- | --- |
| Vehicle and zonal E/E hardware | Heterogeneous SoC and MCU deployment classes, central/zonal topology, TSN-capable Ethernet | Aligned | ZARC-NET-004, ZARC-NET-007, ZARC-PL-018 |
| Vehicle OS and hypervisor | Native Zephyr real-time core; host/hypervisor as optional profile; AAOS as guest | Aligned | ZARC-RT-004, ZARC-HOST-007, ZARC-HOST-011 |
| Middleware and service communication | Typed contracts separated from CAN, Ethernet, SOME/IP, DDS and MQTT binding profiles | Aligned | ZARC-CON-013, ZARC-CON-018, ZARC-NET-010 |
| Vehicle abstraction and data model | Contract catalogue and VSS-aligned signal mapping; no mandated vehicle data model vendor | Partial | ZARC-CON-021, ZARC-ADOPT-019 |
| Application and service layer | Lifecycle-managed services with declared dependencies and resource ownership | Aligned | ZARC-SVC-002, ZARC-SYS-002 |
| Update and fleet lifecycle | Optional update service plus external fleet handoff; no mandatory embedded cloud | Aligned | ZARC-SVC-013, ZARC-HOST-014, ZARC-HOST-015 |
| Cloud and backend services | Outside the platform; telemetry export and campaign control are external interfaces | Out of scope | ZARC-HOST-012, ZARC-HOST-014 |
| Toolchain and engineering | Manifest-driven composition, generated specifications and exchange packages | Aligned | ZARC-PRF-002, ZARC-ENG-023, ZARC-R3-AD-01 |
| Safety, security and evidence | Allocated mechanisms, provider-backed security and attributable evidence | Aligned | ZARC-SAF-001, ZARC-SEC-001, ZARC-VER-022 |

## AI-defined vehicle foundations

The AI-defined vehicle article frames five foundations: zonal architecture,
hardware abstraction, cloud-connected lifecycle, security and heterogeneous
compute. ZARC covers four directly and bounds the fifth.

| Foundation | ZARC position | Verdict | Anchor |
| --- | --- | --- | --- |
| Zonal E/E and central compute | Deployment classes and topology view; zones terminate I/O, central compute hosts brokers and guests | Aligned | ZARC-NET-004, ZARC-PL-023 |
| Hardware abstraction | Typed contracts, transport bindings and platform services isolate applications from silicon and middleware | Aligned | ZARC-CON-001, ZARC-TEC-001 |
| Cloud-connected lifecycle | External telemetry, update campaign and digital-twin exchange; ZARC does not host the cloud | Partial | ZARC-HOST-014, ZARC-HOST-015 |
| Security by design | Deny-by-default access, identity, verified boot, signed update and vulnerability handling interfaces | Aligned | ZARC-ASR-003, ZARC-ASR-026, ZARC-ADOPT-026 |
| Heterogeneous compute for AI | CPU, GPU, NPU and DSP deployment under resource admission; AI remains advisory | Partial | ZARC-SYS-009, ZARC-RT-029, ZARC-ADOPT-054 |

The AI authority boundary is deliberate. ZARC-ADOPT-054 prohibits direct AI
physical-resource authority. Any proposal to let a model command an actuator
changes the product strategy and the active SRS through a change request; it is
not an architecture option. The AI data loop is therefore split: outbound data
and evaluation are external, inbound artefacts pass the model registry and policy
gate, and proposals reach deterministic consumers only.

## Industrialization and cost framing

The Bosch-attributed content emphasizes features, OS and suite layers, central
and zonal compute, and industrialized cost. ZARC aligns with the functional
decomposition but does not claim the commercial result.

| Theme | ZARC position | Verdict |
| --- | --- | --- |
| Feature, OS and suite layering | Capabilities, services, contracts and profiles provide the separation | Aligned |
| Central and zonal compute | Optional P-ZONAL and P-HPC profiles realize the topology | Aligned |
| Factory provisioning and end-of-line | P-MANUFACTURING uses provisioning, configuration binding and service tooling | Aligned |
| Cost, scale and line benefits | No cost model, no scale measurement and no production data | Out of scope |
| Supplier product suite | ZARC is a specification and reference architecture, not a product suite | By design |

Compatibility with an industry description does not imply that a product built
on ZARC will achieve another supplier's cost, timing or industrialization
outcomes. Those outcomes depend on silicon, volumes, supply chain and product
decisions that ZARC does not control.

## Deliberate divergences

| Divergence | Rationale | Consequence |
| --- | --- | --- |
| No mandatory vehicle cloud | ZARC-HOST-015 prohibits a mandatory embedded fleet cloud; connectivity is a product choice | Fleet features require an external backend and a product-owned data policy |
| No direct AI authority | ZARC-ADOPT-054 separates advisory inference from actuation | AI features are additive and degradable; they cannot replace a safety mechanism |
| Contracts independent of middleware | ZARC-CON-018 keeps contracts stable across SOME/IP, DDS and MQTT | Binding selection is a profile and manifest decision |
| Simulation evidence is separate | ZARC-VER-005 distinguishes simulated, SIL/HIL and physical evidence | A simulated pass cannot close a physical or acceptance claim |

## Gaps and actions

| Gap | Action | Owner artefact | Status |
| --- | --- | --- | --- |
| No explicit intrusion-detection requirement in the active SRS | Allocate monitoring under the existing security control framework; raise requirement clarity | CR-016, CMP-016, INT-012 | Proposed |
| No explicit ISO 21448/SOTIF requirement | Treat SOTIF as an analysis lens over existing safety and AI requirements; raise normative applicability | CR-017, 12-safety, 15-ai | Proposed |
| Fleet backend, data residency and campaign service | Keep outside the platform; define handoff and disclosure controls only | ZARC-HOST-014, ZARC-HOST-015 | Boundary recorded |
| Manufacturing line integration | Provide provisioning and EOL interfaces; do not integrate line equipment | ZARC-ADOPT-009, ZARC-ADOPT-077 | Boundary recorded |
| AI model supply chain and drift operations | Model registry, evaluation evidence and external MLOps handoff | ZARC-ADOPT-068, ZARC-ADOPT-070 | Architecture position |
| Cost and industrialization evidence | No measurement; requires product pilots | 26-commercial | Not measured |

## What this annex does not claim

- It does not certify conformity to any external framework, standard or product.
- It does not make the sources normative or add them to the SRS.
- It does not demonstrate that ZARC is "the future" of any market; it records
  structural alignment and explicit divergence.
- It does not change C0 status, requirement acceptance or the draft baseline.
- It does not assert independent review, recipient acceptance or physical evidence.

## Maintenance

Re-read the sources and update this annex when a source materially changes, when
a CR affecting security monitoring, SOTIF or AI authority is disposed, or when a
profile in ARC-030 changes. Requirement changes continue to follow
ZARC-R3-GV-07; this annex cannot amend the active SRS.

## Requirements addressed

ZARC-ADOPT-009, ZARC-ADOPT-019, ZARC-ADOPT-026, ZARC-ADOPT-054, ZARC-ADOPT-068,
ZARC-ADOPT-070, ZARC-ADOPT-077, ZARC-ASR-003, ZARC-ASR-026, ZARC-CON-001,
ZARC-CON-013, ZARC-CON-018, ZARC-CON-021, ZARC-ENG-023, ZARC-HOST-007,
ZARC-HOST-011, ZARC-HOST-012, ZARC-HOST-014, ZARC-HOST-015, ZARC-NET-004,
ZARC-NET-007, ZARC-NET-010, ZARC-PL-018, ZARC-PL-023, ZARC-PRF-002,
ZARC-R3-AD-01, ZARC-R3-GV-07, ZARC-RT-004, ZARC-RT-029, ZARC-SAF-001,
ZARC-SEC-001, ZARC-SVC-002, ZARC-SVC-013, ZARC-SYS-002, ZARC-SYS-009,
ZARC-TEC-001, ZARC-VER-005, ZARC-VER-022.
