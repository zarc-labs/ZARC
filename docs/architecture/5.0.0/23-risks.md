# ARC-023 - Architecture risk register

Status: draft.

## 1. Scales

Probability: H = likely within the current release cycle; M = plausible; L = unlikely but possible.
Impact: H = blocks a profile claim or a commercial milestone; M = forces rework or re-scoping; L = contained local cost.
Scores combine as a qualitative class (e.g. H/H = critical), not a numeric product. No risk is closed in this package; each has an owner role and a trigger. On 2026-12-17 the owner accepted the residual risk of every row under the conditions recorded in [docs/governance/delegated-decisions-2026-12-17.md](../../governance/delegated-decisions-2026-12-17.md) §4; that acceptance waives no required evidence and closes no risk.

All 23 risks are linked to the applicable confirmed strategic decisions in the [owner decision register](owner-decisions.json). These links provide mitigation direction; the owner residual-risk acceptances of 2026-12-17 are recorded per risk in [docs/governance/delegated-decisions-2026-12-17.md](../../governance/delegated-decisions-2026-12-17.md) §4 and mirrored in the [owner decision register](owner-decisions.json); no required evidence is waived and no risk is closed by that acceptance.

## 2. Register

| ID | Risk | Prob | Impact | Mitigation | Trigger to act | Owner role | Anchor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RISK-001 | G1 deadline not met under DMA/cache/flash interference | M | H | Interference analysis, budget admission, early on-target measurement | Any measured miss or jitter over budget on reference board | RT architecture | ZARC-RT-009/010 |
| RISK-002 | Generated codec and validation overhead consumes the timing budget on small MCUs | M | H | Bounded decoder, profiling, minimal-core profile, codec cost budget | Codec cost above allocated share in FE-005 | Software architecture | ZARC-CON-023, ZARC-RT-033 |
| RISK-003 | Virtual-to-physical correlation programme is more expensive than planned | H | M | Start with one behaviour, predefined tolerances, reuse across profiles | First correlation campaign exceeds its allocated effort | Verification lead | ZARC-ENG-012, ZARC-VER-005 |
| RISK-004 | Evidence/data retention conflicts with privacy and regional rules | M | H | Data classes, retention policy per product, compliance kits, minimization | Any product requesting raw telemetry export beyond approved classes | Data owner | ZARC-HOST-014, ZARC-GOV-003 |
| RISK-005 | Twin data schema and retention undefined, causing uncontrolled copies | M | M | Outbound-only contract, provenance, bounded buffering, per-product retention | First twin integration request without approved schema | Data owner | ZARC-ADOPT-019/046 |
| RISK-006 | On-device AI drift monitoring leaks data or exceeds budgets | M | M | Bounded summaries only, data policy, resource budget admission | Model monitoring proposal exceeding data or resource allocation | AI owner | ZARC-ADOPT-067 |
| RISK-007 | Three paid pilots (vehicle, industrial, zonal/HPC) not achieved | H | H | Named owners, agreed scope and budget, published results including negatives | No signed pilot by the planned gate | Commercial lead | ZARC-ADP-001 |
| RISK-008 | Licence or commercial terms (QNX, ASAM, AUTOSAR documents, CARLA Unreal dependency) block a target market | M | H | Licence review per market before pricing; alternatives register; exit paths | Any term that forbids redistribution or offline use | Legal/commercial | ZARC-TEC-002, ZARC-ADOPT-031 |
| RISK-009 | Independent acceptance reviewers cannot be secured, so evidence gates stall | M | H | Identify reviewers and independence declarations before the first gate | Gate date within 30 days with no confirmed reviewer | Quality lead | ZARC-VER-022, ZARC-EVD-002 |
| RISK-010 | Safety case ownership ambiguous between product and platform | M | H | Assumptions of use, explicit allocation, product-owned safety case | Any safety claim without an agreed item definition | Safety lead | ZARC-ASR-001, ZARC-SAF-001 |
| RISK-011 | Silicon errata or component substitution invalidates a support claim | M | M | Errata tracking, stepping records, admission per board revision | New erratum affecting an admitted target | Hardware lead | ZARC-ADOPT-010, ZARC-PL-010 |
| RISK-012 | Safety-relevant tools lack qualification evidence | M | H | Tool confidence assessment, independent review of generated artifacts | Tool used for a safety work product without assessment | Safety/quality | ZARC-ADOPT-033 |
| RISK-013 | Frozen requirement ambiguities discovered late force change requests mid-release | H | M | CR register maintained during design, impact assessment, no silent change | Any allocation decision that cannot cite a requirement | Requirements owner | ZARC-R3-GV-07, ARC-024 |
| RISK-014 | Multi-vendor governance conflict delays decisions or forks the platform | M | M | Neutral governance, decision rights, conflict-of-interest process | A decision contested by a governing member without resolution path | Programme lead | ZARC-GOV-001 |
| RISK-015 | Host/hypervisor performance or isolation variance breaks HPC integration claims | M | M | Isolation substantiation, independent guest lifecycle, measured budgets | Any host update changing observed guest timing | Host integration lead | ZARC-HOST-011/013 |
| RISK-016 | Update or rollback path bricks a unit in the field | L | H | Approved recovery paths only, anti-rollback epoch, staged rollout with pause | Any failed recovery in lab or pilot | Update owner | ZARC-TEC-004, ZARC-ASR-017 |
| RISK-017 | Documentation drifts from the versioned system graph | H | M | Generated views and docs validated in CI, single identifier namespace | Any CI doc/graph mismatch or manual edit bypassing conventions | Architecture lead | ZARC-VER-024 |
| RISK-018 | H1 engineering-workflow handoff does not match real supplier workflows | M | M | Independent corroboration of priority task and lawful access before claims | Pilot user reports workflow mismatch | Adoption lead | ZARC-R3-GV-04 |
| RISK-019 | Architecture package read as compliance or certification evidence | M | H | Claim vocabulary, status labels, review record, no acceptance claims | Any external use of this package as a certificate | Architecture lead | ZARC-ASR-008, ZARC-PRF-003 |
| RISK-020 | Reference port effort on the second silicon vendor exceeds plan | H | M | Thin BSP boundary, vendor support agreements, staged port | Port not booting by its milestone | Platform lead | ZARC-PL-006 |
| RISK-021 | External alignment annex is read as certification, endorsement or a normative adoption of vendor material | M | H | Non-normative label, claim vocabulary, no third-party marks, review before external use | Any external citation of the annex as a certificate or endorsement | Architecture lead | ZARC-PRF-003, ZARC-VER-022 |
| RISK-022 | Profile catalogue is sold or scoped as a pre-validated product configuration | M | H | Exact profile and configuration claims, per-profile evidence, no blanket conformance | Any proposal quoting a profile without its evidence set | Programme lead | ZARC-VER-021, ZARC-ENG-032 |
| RISK-023 | Security monitoring or SOTIF text added before requirement disposition is treated as normative | M | M | CR-016/CR-017 dispositioned for the 5.1.0 lane on 2026-12-17, analysis lens labelled, active SRS untouched | Any claim that monitoring or SOTIF is a closed requirement | Requirements owner | ZARC-R3-GV-07, ZARC-ASR-003 |

## 3. Review cadence

The register is reviewed at each architecture gate and whenever a trigger fires. Closure requires recorded evidence, not elapsed time. Risks that materialise become findings in ARC-027 and, where they change scope, change requests in ARC-024.
