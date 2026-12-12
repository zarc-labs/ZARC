# Deployment profile catalogue

Status: draft architecture, ARC-030. Profile definitions are architecture
positions, not new requirements and not product configurations.

## Purpose

Profiles make the architecture concrete without forking it. A profile selects a
subset of capabilities, deployment classes and binding options while retaining
the same contracts, component responsibilities and evidence rules. This chapter
names the profiles used across the package and states what each one does, what it
does not do, and which evidence remains open.

Profile selection does not relax a requirement. If a selected profile cannot meet
an applicable requirement, admission fails (ZARC-PL-024, ZARC-ENG-032) rather
than silently downgrading the profile.

This catalogue covers runtime and deployment profiles. Programme, governance,
economics, supplier and document profiles remain in their own registers; they are
not runtime configurations.

## Catalog

| Profile | Purpose | Primary components and interfaces | Evidence focus | Principal limit |
| --- | --- | --- | --- | --- |
| P-PLATFORM | Minimum contract, lifecycle, resource and evidence core | CMP-001..009, CMP-012, INT-001..008 | manifest, lifecycle trace, timing and evidence packages | no vehicle network or AI |
| P-SDV | Service-oriented vehicle functions over Ethernet | CMP-002, CMP-003, CMP-009, CMP-011, CMP-019, INT-002..004, INT-026 | service contracts, binding profile, admission report | middleware edition remains a CR-004 decision |
| P-BROKER | Central service broker and transport mediation | CMP-003, CMP-009, CMP-011, CMP-019, INT-003, INT-004, INT-015, INT-026 | broker configuration, partition and transport evidence | broker product is external |
| P-ZONAL | Zone controller terminating I/O and local functions | CMP-005, CMP-010, CMP-011, CMP-012, CMP-015, INT-007, INT-011, INT-025, INT-026 | local timing, gateway and safe-state evidence | zone partitioning is product-specific |
| P-HPC | Central compute with guests and optional hypervisor | CMP-003, CMP-004, CMP-019, INT-002, INT-015 | partition budget, guest isolation and boot evidence | isolation evidence is host-specific |
| P-AAOS | Android Automotive guest for HMI and app lifecycle | CMP-003, CMP-019, INT-002, INT-015 | guest boundary and broker mapping | no real-time or safety authority |
| P-FLEET | Telemetry export and campaign handoff | CMP-012, CMP-017, CMP-018, INT-013, INT-014 | disclosure, export and campaign records | backend and data policy are external |
| P-MANUFACTURING | Provisioning, configuration binding and end-of-line | CMP-007, CMP-008, CMP-016, CMP-017, CMP-030, INT-005, INT-006, INT-013 | provisioning record, identity binding, EOL result | line equipment is external |
| P-UPDATE | Staged verify, activate and roll back | CMP-012, CMP-013, CMP-017, INT-008, INT-013 | package authenticity, activation and rollback evidence | recovery depends on product boot chain |
| P-DIAG | Fault records, sessions and health | CMP-012, CMP-018, INT-008, INT-014 | diagnostic session and fault evidence | service-tool integration is product-specific |
| P-MIGRATION | Coexistence and translation of legacy descriptions | CMP-010, CMP-024, CMP-025, CMP-026, INT-020, INT-021, INT-025 | unsupported-construct report and exit record | no silent semantic conversion |
| P-LEGACY | Existing ECUs behind a gateway or adapter | CMP-010, CMP-011, CMP-024, INT-020, INT-025 | adapter mapping and boundary evidence | legacy behaviour remains legacy |
| P-INTEROP | Independent-peer binding and conformance evidence | CMP-014, CMP-027, INT-010, INT-022, INT-025, INT-026 | pinned binding edition, peer identity, capability matrix | a pass is profile-specific, not acceptance |
| P-COMPANION | UART-linked companion device with a semantic contract | CMP-009, INT-003 | contract mapping and timeout evidence | link capability is product-specific |
| P-VIRTUAL | SIL/HIL fixtures and digital-twin exchange | CMP-014, CMP-020, CMP-021, INT-010, INT-016, INT-017 | simulated evidence class and twin mapping | not physical evidence |
| P-ACCEL | CPU, GPU, NPU and DSP job deployment | CMP-004, CMP-005, CMP-006, INT-007, INT-027 | resource admission, budget and timing evidence | silicon runtime is external |
| P-AI | Advisory inference with policy gate and registry | CMP-012, CMP-022, CMP-023, INT-008, INT-018, INT-019 | model identity, gate decision and drift evidence | no direct physical authority |
| P-SAFETY | Safety supervision and safe-state reactions | CMP-005, CMP-012, CMP-015, INT-007, INT-008, INT-011 | supervision and reaction evidence | no certification claim |
| P-SECURITY | Identity, access, verified boot and update | CMP-016, CMP-017, INT-012, INT-013 | provider, access and boot evidence | provider and audit are product-owned |
| P-INDUSTRIAL | Off-highway and industrial deployment of the same core | CMP-010, CMP-012, CMP-015, CMP-018, INT-008, INT-011, INT-014 | industrial environmental and evidence record | industrial standards and certification are product-owned |
| P-TOOLING | Specification, exchange and verification host | CMP-024, CMP-025, CMP-026, CMP-027, INT-020..022 | tool version, package digest and kit result | no runtime deployment |

## Vehicle compute profiles

### P-ZONAL

A zone controller terminates local sensors and actuators, runs local functions and
forwards traffic that belongs elsewhere. It uses CAN/CAN FD for legacy and
constrained links and Ethernet where the product selects it. The profile must
declare timing classes, gateway rules and safe-state behaviour. It does not
assume that a zone is a safety zone; any safety claim needs the P-SAFETY
allocation and product analysis (ZARC-SAF-001, ZARC-NET-004).

### P-HPC

Central compute hosts brokers, lifecycle management and guests. The optional
hypervisor profile keeps real-time functions on the native core and treats guest
operating systems as untrusted for timing and safety. P-HPC requires evidence of
partition budgets, guest boot and resource ownership; isolation is not assumed
from the hypervisor product name (ZARC-HOST-007, ZARC-HOST-011, ZARC-RT-004).

### P-SDV and P-BROKER

P-SDV exposes vehicle functions as contracted services. P-BROKER is the central
mediation variant. Both depend on a pinned binding profile. SOME/IP, DDS and MQTT
are candidates; the edition and feature set remain open under CR-004. Contracts
stay binding-neutral (ZARC-CON-018, ZARC-NET-010).

### P-AAOS

Android Automotive is a guest for HMI and application lifecycle. It reaches
vehicle functions through the host adapter and broker, never through direct
register or bus access. AAOS cannot own a real-time budget or a safety mechanism
(ZARC-HOST-012).

## Lifecycle profiles

### P-FLEET

P-FLEET exports telemetry and hands update campaigns to an external backend. It
does not embed a mandatory fleet cloud (ZARC-HOST-015). The profile must state the
data classification, retention, disclosure control and the boundary at which the
product backend takes ownership (ZARC-HOST-014).

### P-MANUFACTURING

P-MANUFACTURING covers identity provisioning, key injection, configuration
binding and end-of-line checks. It uses the provisioning and service-tooling
interfaces and records what was provisioned without storing secrets in evidence.
Line equipment, MES and plant integration remain outside the platform
(ZARC-ADOPT-009, ZARC-ADOPT-077).

### P-UPDATE and P-DIAG

P-UPDATE verifies before activation and records rollback or recovery. P-DIAG
provides fault records and sessions. Both reuse the evidence path; neither
creates a separate verdict mechanism (ZARC-SVC-013, ZARC-SVC-025, ZARC-SVC-027).

## Engineering profiles

### P-MIGRATION and P-LEGACY

P-MIGRATION imports DBC, LDF, ARXML and diagnostic descriptions through read-only
adapters and reports unsupported constructs. It must not silently change
semantics, timing or scaling (ZARC-SUP-006). P-LEGACY keeps existing ECUs behind
a declared adapter or gateway and records the boundary; legacy behaviour is not
reclassified as compliant because it is reachable.

### P-VIRTUAL

P-VIRTUAL provides SIL/HIL fixtures and twin exchange. Evidence produced here is
simulated evidence, not physical or acceptance evidence (ZARC-VER-005,
ZARC-VER-014). Twin mapping uses the VSS-aligned exchange schema (ZARC-ADOPT-019).

### P-INTEROP and P-COMPANION

P-INTEROP is the evidence profile for binding interoperability: it names the
pinned edition, the independent peer and the capability matrix, and cannot be
claimed from a self-test (ZARC-NET-001, ZARC-ENG-034). P-COMPANION covers a
UART-linked companion under a semantic contract with exclusive ownership and
timeout rules (ZARC-CON-017).

## AI and accelerator profiles

### P-ACCEL

P-ACCEL deploys work on CPU, GPU, NPU or DSP under resource admission and declared
budgets. A non-AI accelerator job is an ordinary contracted workload. If the job
produces an AI proposal, P-AI applies in addition. Silicon runtimes and drivers
remain external dependencies (ZARC-SYS-009, ZARC-RT-029, ZARC-PL-018).

### P-AI

P-AI composes model registry, policy gate and proposal contracts. Model identity,
evaluation, drift and rollback evidence are required. Inference failure leaves
independent functions running. The profile cannot grant physical authority; that
would require a strategy and SRS change, not a profile option (ZARC-ADOPT-054,
ZARC-ADOPT-068, ZARC-ADOPT-069, ZARC-ADOPT-070, ZARC-ENG-024).

## Assuring profiles

P-SAFETY and P-SECURITY are cross-cutting allocations. They can be combined with
any deployment profile but cannot be claimed from configuration alone. P-SAFETY
requires allocated mechanisms, assumptions and reaction evidence; P-SECURITY
requires provider evidence, deny-by-default decisions and boot/update evidence.
Neither profile asserts certification or compliance (ZARC-SAF-001, ZARC-SEC-001,
ZARC-ASR-003, ZARC-ASR-026).

P-INDUSTRIAL reuses the core, CAN binding, diagnostics and safety mechanisms for
off-highway and industrial products. Environmental, machinery-safety and regional
requirements are product-owned; this catalogue does not transfer automotive
evidence to an industrial product.

P-TOOLING is an offline engineering host: adapters, exchange packages, the
specification toolchain and the conformance kit. It is not a runtime deployment
and produces no vehicle evidence (ZARC-VER-021).

## Composition rules

1. A product manifest selects exactly one deployment profile per execution unit
   and may add cross-cutting profiles.
2. Profile combinations must not create two owners for one resource
   (ZARC-SYS-002).
3. A guest profile cannot supply a real-time or safety function.
4. A simulated profile cannot satisfy a physical evidence claim.
5. A profile that needs an unpinned binding (CR-003, CR-004) is admitted only
   with an explicit open-item record and cannot claim closure.
6. Profile-specific evidence is configuration-specific; a pass in one profile
   does not transfer to another.

## Conformance claims

A conformance claim names the exact profile, configuration, binding edition and
evidence set. Blanket claims such as "ZARC conformant vehicle" are not supported.
The conformance kit reports results; it does not grant acceptance
(ZARC-VER-021, ZARC-ENG-024).

## Open items

| Item | Artefact | Status |
| --- | --- | --- |
| Schema language and edition for P-SDV | CR-003 | Proposed |
| SOME/IP, DDS and MQTT editions and feature sets | CR-004 | Proposed |
| Security monitoring allocation | CR-016 | Proposed |
| SOTIF applicability | CR-017 | Proposed |
| Hypervisor and guest isolation evidence | Product and silicon dependent | Not measured |
| Fleet backend, residency and campaign service | External product boundary | Not in scope |

## Requirements addressed

ZARC-ADOPT-009, ZARC-ADOPT-019, ZARC-ADOPT-054,
ZARC-ADOPT-068, ZARC-ADOPT-069, ZARC-ADOPT-070, ZARC-ADOPT-077, ZARC-ASR-003,
ZARC-ASR-026, ZARC-CON-017, ZARC-CON-018, ZARC-ENG-024, ZARC-ENG-032, ZARC-ENG-034, ZARC-HOST-007,
ZARC-HOST-011, ZARC-HOST-012, ZARC-HOST-014, ZARC-HOST-015, ZARC-NET-004,
ZARC-NET-010, ZARC-PL-018, ZARC-PL-024, ZARC-RT-004, ZARC-RT-029, ZARC-SAF-001,
ZARC-SEC-001, ZARC-SUP-006, ZARC-SVC-013, ZARC-SVC-025, ZARC-SVC-027,
ZARC-SYS-002, ZARC-SYS-009, ZARC-VER-005, ZARC-VER-014, ZARC-VER-021.

## Owner direction: minimum core and composable profiles

The [minimal-core profile direction and assignment inventory](../../governance/minimal-core-profile-direction-2026-12-12.json) retain the exact controlled Profile, scope, applicability and gate for every active requirement. A Core assignment is not a runtime footprint measurement. The catalog and existing composition, applicability and budget evaluators must be reconciled before configuration-specific admission. Disabled capability exclusion requires actual native binary and map evidence. No selected obligation may be waived for cost or convenience.
