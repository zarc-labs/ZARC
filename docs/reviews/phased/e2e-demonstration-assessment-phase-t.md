# Phase T — End-to-End Demonstration Assessment (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-t/demonstration-20261212`
**Scope:** Reproducible engineering reference vehicle, 18-step journey from project creation through evidence export — directive Phase 18

---

## 1. Executive Summary

The ZARC repository provides the infrastructure for an end-to-end engineering demonstration through the virtual lab, Renode simulation, engineering exchange, and evidence verification system. However, no integrated 18-step demonstration journey exists as a single reproducible workflow. The components are in place but require orchestration into a cohesive demonstration.

**Key findings:**

- **Virtual lab** (`simulation/virtual-lab/`) provides orchestration, inventory, scenarios, topology, monitoring, and verification
- **Docker container** (`docker/`) packages the complete lab environment with Renode, Zephyr SDK, and all tools
- **Engineering exchange** (`src/engineering/local_exchange/`) implements H0/H1 supplier-recipient flows
- **Evidence system** (INT-008/009) captures and verifies immutable evidence packages
- **37+ CI workflows** demonstrate automated verification end-to-end
- **No single demonstration script** walks through all 18 steps sequentially
- **Vehicle demonstrator workflow** (`verify-vehicle-demonstrator.yml`) exists as a CI gate

---

## 2. Demonstration Infrastructure Assessment

### 2.1 Available Building Blocks

| Component | Path | Role in Demonstration |
|---|---|---|
| Virtual lab | `simulation/virtual-lab/` | Scenario orchestration |
| Docker lab | `docker/` | Reproducible environment |
| Docker entrypoint | `docker/entrypoint.sh` | Step runner (507 lines) |
| Engineering exchange | `src/engineering/local_exchange/` | H0/H1 flows |
| Evidence recorder | INT-008 | Immutable evidence packages |
| Evidence verifier | INT-009 | Offline verification |
| Architecture validator | `verify_architecture.py` | Structure verification |
| CI workflows | `.github/workflows/` | 37+ automated verifications |
| Vehicle demonstrator | `verify-vehicle-demonstrator.yml` | CI demonstration gate |
| Engineering portal | `src/website/` | Publication |

### 2.2 Docker Lab Capabilities

The Docker lab (`docker/dockerfile`, 119 lines) provides:
- Ubuntu 24.04 base (digest-pinned)
- Zephyr v4.2.0 with SDK 0.17.2
- Renode 1.17.1 with SHA-256 verification
- Python 3.12 with all dependencies
- Step runner with logging and timing (`docker/entrypoint.sh`)
- Compose integration (`docker/compose.yaml`)

---

## 3. Proposed 18-Step Demonstration Journey

Based on the existing infrastructure, the following 18-step journey could be orchestrated:

| Step | Action | Component | Status |
|---|---|---|---|
| 1 | Clone repository | Git | Available |
| 2 | Start Docker lab | `docker compose up` | Available |
| 3 | Verify tool chain | entrypoint step | Available |
| 4 | Load vehicle topology | virtual-lab topology | Available |
| 5 | Initialize Renode simulation | simulation/renode | Available |
| 6 | Load firmware image | virtual-lab inventory | Available |
| 7 | Start firmware execution | Renode platform | Available |
| 8 | Exercise peripheral models | peripheral-models | Available |
| 9 | Validate CAN communication | canfd model + verify workflow | Available |
| 10 | Record timing observations | CMP-005 timing monitor | Design-intent |
| 11 | Capture evidence package | INT-008 evidence recorder | Design-intent |
| 12 | Export engineering exchange | local_exchange H0 export | Available |
| 13 | Import to recipient workspace | local_exchange H1 import | Available |
| 14 | Verify evidence digests | INT-009 verifier | Available |
| 15 | Validate architecture trace | verify_architecture.py | Available |
| 16 | Generate engineering portal | src/website build | Available |
| 17 | Run conformance kit | tests/fixtures/conformance | Available |
| 18 | Produce acceptance report | Governance records | Design-intent |

**Assessment:** Steps 1-9, 12-17 are executable with current infrastructure. Steps 10-11, 18 require runtime implementation of design-intent components.

---

## 4. Reproducibility Assessment

| Aspect | Assessment | Notes |
|---|---|---|
| Environment | Strong — Docker with digest pins | Reproducible build environment |
| Source | Strong — git commit identity | Exact source reproduction |
| Configuration | Strong — virtual lab topology files | Declarative topology |
| Firmware | Strong — digest-verified images | Binary identity verified |
| Results | Partial — evidence system designed but not fully implemented | INT-008/009 design-intent |
| Timing | Partial — deterministic execution architecturally defined | Seed recording required |

---

## 5. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| T-001 | WARNING | No integrated 18-step demonstration script | Create a single orchestration script that walks through all steps |
| T-002 | WARNING | Evidence recording (INT-008) is design-intent | Implement runtime evidence recorder for complete demonstration |
| T-003 | SUGGESTION | Vehicle demonstrator CI workflow exists but is limited | Expand `verify-vehicle-demonstrator.yml` to cover full journey |
| T-004 | SUGGESTION | No recorded demonstration output | Record and publish a complete demonstration run as evidence |
| T-005 | NOTE | Docker lab provides strong reproducibility | Digest-pinned tools and compose integration are excellent |
| T-006 | NOTE | 12 of 18 steps are executable today | Strong foundation — remaining steps need runtime implementation |
