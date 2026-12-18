# Realization and acceptance path (ZARC 5.0.0)


Commit pin: 6c2d3dd931f6160e37ef81b81891b6733bc3f0a7
This document maps each review domain from its **genuinely-executed** state to full
acceptance, names the owner, and states the exact gate or artifact that must be produced.
It is the honest counterpart to the stale single-figure scores: it does not claim any
layer that has not actually run.

- Historical evidence-backed status generator: [historical script](https://github.com/zarc-labs/ZARC/blob/69bcacce7b4f9faa0a9d655793781e1e10d76ee9/tools/realization_harness.py) (retired from the active tree).
- Authoritative outputs: `build/realization/REALIZATION_DASHBOARD.md`, `build/realization/REALIZATION_STATUS.json`
- Authoritative acceptance gate: `simulation/virtual-lab/verification/p01_gate.py`

## Realization layers

| Layer | Definition | Closed by |
| --- | --- | --- |
| L1 Allocated | req/clause -> capability/component/subsystem | repository (done) |
| L2 Linked | candidate design + source + test references | repository (done where applicable) |
| L3 Assessed | engineering disposition recorded | repository (done) |
| L4 Host/SIM executed | a real suite ran and passed | CI + local reproducible suites |
| L5 Independent review | named independent human verdict | a person + independence declaration |
| L6 Physical/HIL | real board / hardware-in-the-loop | hardware + CI native builds |
| L7 Certification/acceptance | profile acceptance, conformance | acceptance/certification decision |

**Current ceiling:** L1 100%, L3 100%, L2 ~83% (tri-artifact, 426 obligations), L4 executed for
the VHL/network/integrity subset and for the explicitly linked unit selectors (287 of 426
obligations carried a passing linked unit result on the Windows host at `8885d0ca`, 308 of
426 on the Linux CI runner). L5–L7 are **0 and externally gated** — they cannot be closed
by self-execution.

## L4 unit execution evidence

A unit record names what ran. `python -m engineering pipeline record-unit-execution
--linked-only` runs exactly the selectors the candidate register pins to an obligation,
joins each outcome to its own obligation without inheriting a parent result, and writes
`build/execution/unit-execution.json` bound to one clean revision, manifest digest and
host. `python -m engineering evidence execution-evidence` reads that record back: it
recomputes the trace summary instead of trusting it, refuses a record bound to another
revision, refuses any record that claims acceptance, reports the per-obligation states
and exits 0 only for a `PASS` verdict, 1 when the record is sound but a linked selector did
not pass, and 2 when it refuses the record. The workflow turns a 2 into a failed job and a 1
into a warning: a recorded non-passing selector is a result, not a broken run.
`.github/workflows/record-requirement-execution.yml` runs the pair on exact main pushes
and pull requests, installs the declared verification runtime with the CPU PyTorch build
the inference evaluation requires, and retains the record with both resolved installation
reports. Evidence for a revision is therefore a retained artifact, not a claim.

Observed at `8885d0ca`, Windows AMD64, Python 3.14.10, 830 linked selectors (788 PASS,
37 SKIPPED, 5 ERROR, 1 FAIL), and in the same route's Linux run over the same 830 selectors:

| Evidence state | Windows host | Linux runner |
| --- | --- | --- |
| Linked unit tests passed | 287 of 426 | 308 of 426 |
| Linked unit tests not all passed | 25 | 4 |
| No explicit unit selector | 114 | 114 |

Read both as a floor, not a ceiling. A skipped selector records no result: 37 were skipped
on the Windows host for want of a native compiler, PTY or sysfs, and the Linux runner covers
most of them; the four selectors that skip there leave their obligations not all passed
rather than promoted. 114 obligations carry no unit selector at all, so no unit
record can ever reach them. Acceptance stays `NOT RUN`, and the register's `Evidence`
column is deliberately unchanged.

### Native host join

`native-review.yml` compiles `src/runtime/core/tests` and runs it under CTest with the
undefined-behaviour sanitizer on gcc and clang. `python -m engineering evidence
native-evidence` joins that run to the obligations whose candidate links name those tests:
the build writes `compile_commands.json`, the CTest inventory (`ctest --show-only=json-v1`)
and a JUnit report, and the tool maps each declared native selector's test path to the target
that compiled it, that target to the test that runs it, and that test to its recorded outcome.
A declared path no target compiles is reported as `NO HOST TARGET` rather than assumed to
pass, and a failing native test fails the job.

Of the 114 obligations without a Python selector, 50 declare a native test path (29 of them
compiled by the host tests project), 63 declare no test artifact at all, and 1 declares a
Python test. The 63 still have no executable route: each needs either a test or an explicit
analysis or inspection route, and the evidence reports name them instead of counting them as
covered. Native host execution is not target execution, hardware qualification or acceptance.

## Per-domain path to acceptance

| Domain | L1–L3 | L4 (host/sim) | What closes L5–L7 | Owner | Gate / issue |
| --- | --- | --- | --- | --- | --- |
| Virtual Hardware Lab | done | 18/18 scenarios + models + monitoring + 12/12 operational checklist | CI native-build evidence (`build/p01*`) for `PASS_SCOPED`; physical correlation | CI/host + Hardware | `p01_gate.py`, issue #356 |
| Runtime Core | done | model timing/resource only | physical workload timing + full footprint (RISK-001/002), CR-002 pinning | Runtime + Requirements board | CR-002, #391 |
| Engineering Services | done | traceability/registration integrity only | independent supplier H1 handoff, formal config audit | Adoption + Quality | #319, #379 |
| Network/Communication | done | 89 protocol model tests (9 protocols), model-only | per-protocol physical/HIL conformance, independent peer (CR-012) | Verification lead | CR-012, #356 |
| Verification/Validation | done | register + traceability + P01 gate ran (verdict captured) | linked unit route executes and reports (see L4 above); acceptance 0/382 -> H0 batch, then H1/H2; independent review ZARC-VER-022 | Quality | #318, #391 |
| Architecture/Design | done | structure/validator green | F14 independent human review + signed verdict, F1 freeze/tag | Independent reviewer | #318, ARC-027 F1–F15 |
| Platform/Host | done | host tools exercised on the development host; consolidated main verification **not yet evidenced** at `8101c5bd` (`main-verification.yml` triggers on push to `main`; its run for this commit was still in progress at the 2026-12-16 observation and no prior successful consolidated main run exists in visible history) | cross-platform + performance characterization on targets | Platform/host | #379 |
| Standards Compliance | done (identified) | alignment recorded ARC-029/030 | conformance/profile testing by accredited body (no C0→C+ self-claim) | Standards + cert body | ARC-029/030 |
| Assurance/Safety | done (concepts) | none | safety/security assessment, CR-001/007/016/017 dispositions, certification | Safety/Security boards | CR-001/007/016/017 |
| Support/Maintenance | done | service framework structure | support/maintenance procedures executed + diagnostics coverage | Support lead | #373 |

## Baseline approval route

`python -m engineering governance baseline-approval status` reports the three acts the
baseline record leaves `NOT RECORDED` — the formal requirements signature, the independent
review and the freeze — and `--require-recorded` exits non-zero while any of them is
missing. Two of the three now have a producing command:

- `... sign --key <delegate key> --signer <principal> --scope "<what is approved>"` builds the
  exact canonical decision object `docs/verify_requirements_5.py` recomputes, signs it in the
  `zarc-requirements-approval` namespace, and writes `approval.json` only after the signature
  verifies against `.github/allowed-signers`.
- `... freeze --tag <name>` refuses unless the approval verifies with `--require-approved`,
  refuses a dirty tree, creates the annotated signed tag and binds it into
  `docs/architecture/5.0.0/baseline.json`.

What remains is not code: the delegate must hold the private key, and the independent
reviewer must state their independence. `status` keeps saying `NOT RECORDED` until both
exist, and the smoke test publishes that state on every run.

## Explicitly not claimed

- No requirement's `Evidence` field in the controlled register is promoted from `NOT RUN`.
- No conformance above **C0** is asserted.
- A host/sim operational checklist (12/12) is **not** scoped/full/physical acceptance; the
  `p01_gate.py` verdict remains authoritative and currently `FAIL`/`BLOCKED`/`NOT RUN` locally.
- Draft merge and CI green are development signals, not independent approval (ARC-027 §4).

## What "as much as possible now" already reached

1. Structural traceability 100% (382/46, 0 orphans) — verified.
2. VHL executable at host/sim: 18/18 scenarios, time-sync PASS, resource 100%, Studio COMPLETE.
3. Network protocol **models** validated (89 tests).
4. CR-001..017 carry **proposed dispositions** (genuinely advanced to "Proposed", awaiting the boards).
5. All 428 obligations carry an engineering disposition (assessed).

## Remaining (external) to reach L5–L7

1. CI native-build evidence for P01 (4 ECU + HPC images) so `p01_gate.py` reaches `PASS_SCOPED`.
2. Assign an independent reviewer with a recorded independence declaration (ZARC-VER-022); record the verdict.
3. Physical/HIL validation campaign on real boards for the 158 physical/release-scoped requirements (P=153, R=5) and the 17 HIL-method requirements.
4. Requirements-board dispositions for CR-001..017; safety/security assessment; standards conformance by an accredited body.

Until items 1–4 complete with retained, revision-bound evidence, the honest maximum is
**L4 scoped**; product acceptance is `NOT RUN` and conformance is `C0`.
