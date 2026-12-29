# Phase N — Reliability and Defensive Security Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-n/security-reliability-20261212`
**Scope:** Secure-by-design review, input validation, least-privilege, local-first processing, bounded resource consumption, audit trails — directive Phase 13

---

## 1. Executive Summary

The ZARC repository implements security and reliability measures through architectural design, dependency integrity controls, CI/CD security, and evidence verification. The security concept (ARC-013) defines identity, keys, crypto, and access services (CMP-016). The architecture enforces fail-closed admission, bounded resource consumption, and audit trails through the evidence system.

**Key findings:**

- **Secure-by-design principles** are embedded in the architecture: fail-closed admission, typed error propagation, no silent error-to-success conversion
- **Dependency integrity** is strong: SHA-256 hash pins for all critical dependencies, allowed-signers for git commit verification
- **CI/CD security** is well-configured: `persist-credentials: false` on all checkouts, minimal permissions (`contents: read`), path-filtered triggers
- **Docker security** uses digest-pinned base images, SHA-256 verified tool downloads, non-root execution where possible
- **Evidence system** provides audit trails through immutable evidence packages with digests and provenance
- **No runtime security hardening** (MPU/MMU configuration, stack canaries, ASLR) is implemented — these are design-intent per architecture

---

## 2. Secure-by-Design Assessment

### 2.1 Input Validation

| Boundary | Validation | Assessment |
|---|---|---|
| Contract invocation | Schema validation, size/length/nesting checks (ZARC-CON-023) | Design-intent |
| Engineering exchange | JSON Schema validation (draft 2020-12) | Implemented |
| CI workflow inputs | Path filters, branch restrictions | Implemented |
| Docker entrypoint | `set -uo pipefail`, step validation | Implemented |
| Python CLI | argparse with subcommand validation | Implemented |

### 2.2 Least-Privilege

| Component | Privilege Level | Assessment |
|---|---|---|
| CI workflows | `permissions: contents: read` | Correct — minimal read access |
| Checkout actions | `persist-credentials: false` | Correct — no credential leakage |
| Docker container | Runs as build user, switches for serve | Partial — serve binds 0.0.0.0:8080 |
| Python tooling | No elevated privileges required | Correct — local-first processing |
| Renode simulation | No network access required | Correct — isolated simulation |

### 2.3 Local-First Processing

- Engineering tooling runs entirely offline (H0 host environment)
- No mandatory cloud services or network accounts
- Exchange packages are file-based with digest verification
- Virtual lab runs in Docker without external network access

---

## 3. Dependency Integrity Assessment

### 3.1 Hash Pinning

| Dependency File | Hash Pins | Notes |
|---|---|---|
| `build-requirements.txt` | Yes — SHA-256 | Full transitive wheel hashes |
| `verification-requirements.txt` | Yes — SHA-256 | Full transitive wheel hashes |
| `native-verification-requirements.txt` | Yes — SHA-256 | Full transitive wheel hashes |
| `platform-verification-requirements.txt` | Yes — SHA-256 | Full transitive wheel hashes, resolved for CPython 3.12 on Linux x86-64 |
| `studio-mdf-verification-requirements.txt` | Yes — SHA-256 | Full transitive wheel hashes, resolved for CPython 3.12 on Linux x86-64 |
| `inference-verification-requirements.txt` | Yes — SHA-256 | Full transitive wheel hashes for the `torch==2.10.0+cpu` closure from the PyTorch CPU index |
| `verification-poppler-lock.txt` | Yes — SHA-256 | Poppler lock file (sha256sum format, `.deb` packages; not a pip lock) |

### 3.2 Tool Verification

| Tool | Version | Verification |
|---|---|---|
| Zephyr SDK | 0.17.2 | SHA-256 digest in Dockerfile |
| Renode | 1.17.1 | SHA-256 digest from GitHub releases |
| Zephyr | v4.2.0 | Git tag with commit verification |
| Ubuntu base | 24.04 | Digest-pinned (`@sha256:...`) |

### 3.3 Git Commit Signatures

- `.github/allowed-signers/requirements-v3.0.0` defines accepted signers
- `verify-signed-records.yml` workflow validates signed records
- REUSE.toml provides SPDX license annotations

---

## 4. Bounded Resource Consumption

| Resource | Bound | Enforcement |
|---|---|---|
| Python output streams | Not explicitly bounded | Design-intent (ZARC-RT-012) |
| Docker build | Layer caching, multi-stage | Standard Docker practice |
| CI workflow timeout | `timeout-minutes` on all jobs | 5-15 minute budgets per workflow |
| Memory (runtime) | 20% headroom required | Manifest-based admission (ZARC-ADOPT-053) |
| Stack (runtime) | Static with high-water measurement | Design-intent (ZARC-RT-013) |
| Queue occupancy | <80% required | Timing observation (CMP-005) |

### 4.1 Correction — measured CI job bounds, 2026-12-29

The row above stated "5-15 minute budgets per workflow". That was not true when it was written and it is
still not true now; the measured state is recorded here rather than silently restated in the table.

- Every job that runs on a runner now declares a `timeout-minutes` bound. Before this correction,
  `verify-xil-native.yml : contract` declared none, so a hang there could occupy a runner for the
  platform default instead of the intended budget.
- 21 job bounds were tightened against measured run history (worst observed duration across standalone,
  reusable-call and consolidated contexts, with a 2x margin).
- 15 jobs still run above 15 minutes and each states its measurement inline in the workflow: the Renode
  HPC campaign (`verify-renode.yml : p01-hpc`, worst observed 13,869 s) and the Studio recording soak
  (`verify-studio-recordings.yml : synthetic-soak`, 3,650 s) are the largest. A 15-minute cap on those
  legs would fail them rather than speed them, so the bound stays above the measurement and the
  measurement is cited at the site.
- `verify-renode.yml : sil` is recorded as needing a split, not a larger number: it was cancelled at its
  35-minute bound twice (2,117 s), which is the bound firing, not the test failing.
- The pre-merge gate chain is unaffected: `premerge_budget` still reports 55 declared minutes against
  `PREMERGE_MAX_TOTAL_TIMEOUT = 60`.

This section describes bounds, not durations yet achieved: a bound is a ceiling, and no claim here says a
run completed within it.

---

## 5. Audit Trail Assessment

| Trail | Implementation | Coverage |
|---|---|---|
| Evidence packages | INT-008 with digests, requirement IDs, method, environment | Complete for verified runs |
| Provenance register | CMP-029 (13 requirements) | Tracked provenance |
| Governance records | CMP-028 (30 requirements) | Baseline, change, review |
| CI logs | GitHub Actions run history | Complete for all workflow runs |
| Git history | Full commit history with signed records | Complete |

---

## 6. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| N-001 | WARNING | No runtime security hardening implemented | Implement MPU/MMU configuration, stack canaries when runtime is production |
| N-002 | WARNING | Two dependency files intentionally without hash pins | Add hash pins or document risk acceptance formally |
| N-003 | SUGGESTION | Docker serve binds to 0.0.0.0:8080 | Consider binding to 127.0.0.1 with explicit port mapping |
| N-004 | SUGGESTION | No dependency vulnerability scanning | Add Dependabot or similar automated vulnerability scanning |
| N-005 | NOTE | CI/CD security posture is strong | persist-credentials: false, minimal permissions, path filters |
| N-006 | NOTE | Evidence system provides strong audit trails | INT-008/009 with provenance is well-designed |
