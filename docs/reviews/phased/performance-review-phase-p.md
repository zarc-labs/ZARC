# Phase P — Measurable Performance Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-p/performance-20261212`
**Scope:** Reference computer, workload catalog, performance baselines, regression gates — directive Phase 15

---

## 1. Executive Summary

The ZARC repository defines performance budgets at the architecture level (ARC-020 NFR allocation) with 20% headroom requirements for memory and 80% queue occupancy limits. However, no formal performance measurement infrastructure, reference computer definition, or regression gates exist. Performance is managed through design constraints rather than measured baselines.

**Key findings:**

- **Architecture budgets defined:** 20% memory headroom, 80% queue occupancy, 10 ms class timing (ARC-020, ARC-005)
- **No reference computer defined** — no standardized hardware for performance comparison
- **No workload catalog** — no standardized benchmark scenarios
- **No performance regression gates** — CI workflows check correctness, not performance
- **CI timeout budgets** (5-15 minutes) are wall-clock limits, not performance measurements
- **Timing observation** is architecturally defined (INT-007, CMP-005) but not measured in CI

---

## 2. Architecture Performance Budgets

| Budget | Value | Source | Enforcement |
|---|---|---|---|
| CPU headroom | 20% | ARC-005, ZARC-ADOPT-053 | Manifest admission |
| Memory headroom | 20% | ZARC-RT-012 | Manifest admission |
| Queue occupancy | <80% | ARC-005 | Timing observation (CMP-005) |
| Timing class | 10 ms | ARC-005 | Scheduler (CMP-004) |
| ISR hold time | Bounded | ZARC-RT-003, ZARC-RT-007 | Design constraint |
| Stack measurement | High-water mark | ZARC-RT-013 | Static allocation |

---

## 3. Performance Measurement Gaps

### 3.1 Missing Infrastructure

| Component | Status | Notes |
|---|---|---|
| Reference computer | Not defined | No standardized hardware specification |
| Workload catalog | Not defined | No benchmark scenarios |
| Cold startup measurement | Not implemented | — |
| UI response time | N/A | ZARC runtime has no UI |
| Rendering performance | N/A | No rendering in runtime |
| Memory profiling | Design-intent | High-water mark (ZARC-RT-013) |
| CPU profiling | Design-intent | Overhead measured (ZARC-RT-033) |
| CI performance gates | Not implemented | Correctness only |

### 3.2 Existing Timing Infrastructure

| Component | Capability | Measurement |
|---|---|---|
| INT-007 (timing telemetry) | Record-only timing data | Designed but not measured in CI |
| CMP-005 (timing monitor) | Misses, headroom, queue occupancy | Designed for runtime observation |
| TSN TAPRIO | Kernel-level scheduling | Verified in CI (correctness, not performance) |
| Lockstep provider | Cycle-accurate execution | Deterministic, not benchmarked |

---

## 4. CI Performance Characteristics

| Workflow | Typical Duration | Bottleneck |
|---|---|---|
| `verify.yml` | 1-2 min | Python test discovery |
| `verify-native-core.yml` | 3-5 min | CMake build + CTest |
| `verify-renode.yml` | 5-10 min | Renode simulation startup |
| `verify-studio-integration.yml` | 5-10 min | Cross-repo dependency |
| `publish-engineering-portal.yml` | 3-5 min | Site generation |

---

## 5. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| P-001 | WARNING | No reference computer defined | Define and document a reference computer specification |
| P-002 | WARNING | No workload catalog | Create benchmark scenarios for key workloads |
| P-003 | WARNING | No performance regression gates | Add timing benchmarks to CI with baseline comparison |
| P-004 | SUGGESTION | No memory profiling in CI | Add high-water mark reporting to runtime tests |
| P-005 | SUGGESTION | No CPU profiling in CI | Add cycle count or instruction count reporting |
| P-006 | NOTE | Architecture budgets are well-defined | 20% headroom, 80% queue limits provide clear targets |
