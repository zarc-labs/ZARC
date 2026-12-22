# ARC-001 - Architecture context and scope

Status: draft. Active revision: `requirements-v3.0.0-terminology-draft.1` (PENDING, acceptance NOT RUN), recorded commit `7b8192f`.

## 1. What is being architected

The active SRS defines ZARC as a vendor-neutral engineering interoperability and evidence specification with a reference workflow and an embedded reference implementation (SRS §2.1). The architecture therefore covers two intertwined products:

1. **The specification product** - versioned rules, profiles, contract semantics, conformance assets, and the evidence model that lets two organisations exchange verifiable engineering evidence (scopes D, R).
2. **The reference implementation product** - a native Zephyr-based runtime, its services, contracts, manifest, evidence harness and optional deployment profiles that demonstrate the specification under LAB (G1-G3) and selected P profiles (G4-G5).

The first adoptable increment (H0) deliberately exercises the engineering exchange on existing hosts without vehicle control; architecture must not presuppose vehicle deployment for H0 (SRS §2.2, §6.1).

## 2. System boundary

Inside the architecture: contracts and semantics, platform manifest and configuration resolution, service lifecycle, real-time execution budgets, evidence generation and verification interfaces, optional profile components (HPC/hypervisor, safety, security, AI, update, diagnostics, virtualisation, zonal, industrial), and the specification's governance artefacts expressed as requirements.

Outside the architecture: native tools and licences, the recipient's right to disclose/reuse, independent acceptance, execution-platform authority for physical actions, vehicle-level safety/security/regulatory decisions, and certification/recognition decisions (SRS §2.1 boundary table).

## 3. Scopes and architecture relevance

| Scope | Count | Architecture consequence |
| --- | --- | --- |
| H0 Local input check | 15 | Exchange and validation must run read-only on declared engineering hosts with no runtime dependency (ZARC-ENG-001/002, ZARC-VER-001/003). |
| H1 Independent handoff | 17 | Identity, scope binding, change trace, matched comparison and exit must be demonstrable between organisations. |
| D Stable specification | 29 | Contract syntax/semantics, profile catalog, versioning and governance must be independently implementable. |
| LAB Embedded reference | 121 | The reference runtime, service model, manifest and budgets are normative for the LAB scope. |
| P Deployment profile | 153 | Optional profiles are selectable configurations with their own evidence, never defaults. |
| PORT Portfolio outcome | 40 | Outcomes are programme claims supported by sampled configurations. |
| R Formal recognition | 5 | Evidence must be portable to external assessment routes. |

Counts are computed from the active register (`requirements.csv`), not from prose.

## 4. Profile structure assumed by the architecture

Profiles named in the register include Core, Engineering handoff, Public specification, Programme/Governance, Programme/Adoption, Programme/Economics, Programme/Manufacturing, Programme/Supplier, P-PLATFORM, P-HPC, P-ZONAL, P-SAFETY, P-SECURITY, P-AI, P-VIRTUAL, P-INTEROP (+ P-DIAG, P-SDV, P-BROKER, P-LEGACY, P-AAOS, P-FLEET, P-MIGRATION), P-UPDATE, P-TOOLING, P-INDUSTRIAL, and provider/accelerator/power/calibration/data/companion/SMP/ZBUS sub-profiles. The architecture treats these as variation points (`VIEW-018`), not as separate products. Deployment profiles are catalogued in ARC-030; programme and document profiles remain in their registers.

## 5. External actors and systems

- Supplier engineering team and recipient engineering team (exchange endpoints).
- Native authoring/verification tools connected through versioned adapters.
- Independent assessor / certification body (R scope).
- Operating system and hardware providers (Zephyr, optional Linux/hypervisor/host profiles).
- Network peers and vehicle networks (CAN/CAN FD, Ethernet, service-oriented middleware) for P profiles.
- Simulation and HIL fixtures, digital-twin consumers, MLOps/AI tooling for selected profiles.
- Supply chain: silicon, tool and service suppliers (ZARC-SUP-*).

## 6. Constraints carried into the architecture

1. Native Zephyr is the only mandatory runtime (ZARC-RT-001); all other environments are selectable profiles.
2. Autonomy without a host is required for the core (ZARC-SYS-001); one resource owner per resource (ZARC-SYS-002).
3. Timing budgets are binding: 10 ms deadline class, 20 % headroom, queue occupancy below 80 % (ZARC-RT-010/012/013 and related RT requirements).
4. Contracts must be typed and versioned; transport is a binding, not the contract (ZARC-CON-*).
5. Evidence must be reproducible and attributable; NOT RUN is not PASS (ZARC-VER-*, ZARC-EVD-*).
6. AI has no direct physical authority (ZARC-ADP-001, ZARC-ASR-005).
7. No certification claim may be derived from the architecture package itself.

## 7. Architecture assumptions (to be validated, not requirements)

| ID | Assumption | Consequence if false |
| --- | --- | --- |
| A-01 | A Zephyr board support package with the required timing fidelity exists for LAB targets. | LAB timing evidence cannot be produced; substitute target or simulation with declared fidelity. |
| A-02 | Contract schemas can be represented in a neutral schema language and mapped to at least two transports. | Contract neutrality is limited; profile evidence restricted. |
| A-03 | Evidence artefacts can be canonicalised for hashing across platforms. | Cross-organisation reproducibility claims weaken. |
| A-04 | Suppliers will accept adapter-based integration rather than modifying native tools. | H0/H1 adoption cost rises; exit story weakens. |

Assumptions are reviewed in `27-readiness.md` and tracked in `23-risks.md`.

## 8. Out of scope for this phase

Production source code, hardware selection for a specific vehicle programme, certification evidence, commercial contracts, and any change to the active SRS. Findings requiring SRS change are in `24-change-requests.md`.

Public SDV and AI-defined vehicle sources are non-normative and outside the requirements baseline. Their use is limited to the alignment assessment in ARC-029; no source text is adopted as a requirement and no third-party product claim is endorsed.

## 9. Architecture context view

See `views/VIEW-001-context.mmd` (rendered `VIEW-001-context.svg`).
