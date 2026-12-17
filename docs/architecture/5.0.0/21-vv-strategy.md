# ARC-021 - Verification and validation strategy

Status: draft.

## 1. Principle

Verification is planned per requirement, executed at the allocated level, and recorded with exact configuration. An evidence record is a claim about a run; acceptance is a separate decision by a named, independent reviewer (ZARC-VER-022, ZARC-EVD-002). The architecture package has passed structural verification and scoped development tests exist separately. The traceability register carries acceptance plans, not acceptance results.

## 2. Levels and methods

| Level | Method | Environment | Typical targets |
| --- | --- | --- | --- |
| Requirement review | Inspection, analysis | Offline | Contract semantics, assumptions, safety allocations |
| Unit | Automated tests, boundary and negative cases | Host/SIL | Parsers, allocators, state machines |
| Integration | Contract conformance | SIL, target | Interface behaviours, lifecycle |
| Target | On-target timing and resource measurement | HIL/physical | Deadlines, budgets, watchdog, reset |
| System | Scenario-based end-to-end | HIL, SIL with correlation | Flows in ARC-005 |
| Interoperability | Independent peer conformance | Lab | CAN, Ethernet, SOME/IP, diagnostic |
| Analysis | Static, timing, fault, safety/security | Offline | Interference, FTTI, TARA, tool confidence |

Requirement applicability derives from approved manifests, not manual toggles (ZARC-VER-023). Every applicable requirement is verified with positive, negative and boundary cases, or an approved rationale is recorded for an inapplicable category (ZARC-VER-011).

## 3. Evidence model

Each result produces an evidence record (INT-008) with: requirement ID, profile, configuration identity, build identity, environment class, input data identity, raw observations, verdict, reviewer and independent acceptance decision. Test reports record exact configuration and raw observations (ZARC-VER-004). Measurement records state timing source, uncertainty, conditions and sample scope (ZARC-VER-009). The verifier (INT-009) checks record integrity; it does not decide acceptance.

## 4. Simulation and physical correlation

Simulation results are labelled simulated. A simulation claim states model limits and the required physical correlation (ZARC-VER-005). Correlation tolerances are predefined per behaviour (ZARC-ENG-012). Simulated evidence can be reused for a different purpose only under an explicit reuse contract (ZARC-EVD-002).

## 5. CI and regression

All admitted release configurations plus an approved feature-interaction coverage set build and verify in CI with pinned inputs and enforced regression/resource budgets (ZARC-VER-016). Toolchains and upstream inputs are pinned (ZARC-VER-002). Coverage is tracked at the allocated assurance level with justified unreachable code and reviewed exclusions (ZARC-VER-012). CI verifies requirements integrity, traceability, architecture consistency and scoped candidate software. Host coverage is collected with branch information; native host coverage is collected separately. Neither substitutes for approved profile coverage or independent acceptance.

## 6. Gates

- **G0/G1 (lab):** core behaviours, contract semantics, timing on target.
- **G2-G5 (product):** expanded profiles, host integration, safety/security profiles, release evidence pack.
- **Evidence gate:** acceptance is rejected when required verification is missing (ZARC-VER-006).
- **Release evidence pack:** identifies artifacts with provenance, dependency inventory, licence obligations, support policy and evidence identifiers (ZARC-VER-003).

## 7. Traceability and impact

Every requirement traces bidirectionally from need through allocation to evidence (ZARC-VER-001). Every change triggers trace-based impact assessment including previously accepted evidence (ZARC-VER-021). The generator in ARC-019 enforces the structure; the impact assessment remains a human decision recorded in the CR register (ARC-024).

## 8. Independence and review

The accountable reviewer and required independence are identified per acceptance verdict, including organisation, competence and conflict-of-interest declaration (ZARC-VER-022). AI-generated artifacts carry the same controls as human-authored artifacts (ZARC-VER-019). AI cannot grant an acceptance verdict (ZARC-ENG-024).

## 9. Current status

| Area | Status | Evidence |
| --- | --- | --- |
| Requirements baseline integrity | PASS (recorded) | baseline.json verifier output |
| Traceability structure | PASS (generated) | traceability-report.md |
| Architecture package consistency | Executed in CI | src/engineering/tooling/architecture/verify_architecture.py; structural verification only |
| Repository package import direction | Executed in CI | src/engineering/tooling/architecture/package_layering.py and .github/workflows/verify-package-layering.yml; generated census compared with docs/architecture/5.0.0/package-layering.md |
| Candidate software development verification | Executed in scoped workflows | Exact revision CI and implementation register; qualification and acceptance NOT RUN |
| Acceptance of any profile | NOT RUN | none |

No row above may be promoted to "accepted" without an independent human verdict.

## 10. Profile claim verification

A profile claim is verified only for the exact configuration, binding edition and evidence set it names (NFR-027). ARC-030 defines the selections; the conformance kit reports results but does not grant acceptance. A simulated profile result stays simulated, and a pass in one profile does not transfer to another (ZARC-VER-005, ZARC-VER-021). CR-016 and CR-017 received owner dispositions on 2026-12-17 for the 5.1.0 lane ([docs/governance/delegated-decisions-2026-12-17.md](../../governance/delegated-decisions-2026-12-17.md) §3); security monitoring and SOTIF evidence remain open until that lane's allocated work products are approved.

## Owner direction — continuous comprehensive verification

The [approved direction](../../governance/continuous-verification-direction-2026-12-12.json) retains ARC-021 and existing verification pipelines. Review every applicable requirement and independently scoped clause at its allocated level, with explicit test selectors, exact-revision evidence, justified exclusions and impact review. Queued or missing results are not passes; virtual evidence is not physical qualification. Independent human acceptance remains separate. This direction adds no execution evidence.
