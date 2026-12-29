# ZARC 3.0.0 - Master Traceability Metrics

**Generated file.** `python -m engineering evidence master-rtm` rewrites it;
`--check` fails when the committed copy no longer matches the registers.

- Input digest: `sha256:1308c217fd728a86bbd2e7fad795a9298df3e4d98f77b6eaaf96c587f07ec1b2`
- Matrix rows: BASELINE_CLAUSE 46, BASELINE_REQUIREMENT 382, CROSS_REPO_CANDIDATE 161
- Every metric publishes numerator, denominator, formula and exclusions.
- No metric is an acceptance, approval or certification claim.

## 1. Metrics

| Metric | Numerator | Denominator | Value |
| --- | ---: | ---: | ---: |
| requirements_analysis_coverage | 428 | 428 | 100.0% |
| stakeholder_need_traceability | 54 | 54 | 100.0% |
| obligation_candidate_link_coverage | 428 | 428 | 100.0% |
| architecture_allocation_coverage | 428 | 428 | 100.0% |
| source_realization_traceability | 420 | 428 | 98.1% |
| unit_selector_traceability | 334 | 382 | 87.4% |
| test_path_traceability | 422 | 428 | 98.6% |
| executed_verification_coverage | 0 | 382 | 0.0% |
| evidence_integrity | 0 | 382 | 0.0% |
| in_tree_evidence_binding_coverage | 0 | 428 | 0.0% |
| integration_verification_coverage | 0 | 382 | 0.0% |
| physical_verification_planning | 18 | 18 | 100.0% |
| unreviewed_blanket_allocations | 0 | 382 | 0.0% |
| cross_repo_mirror_coverage_studio | 71 | 71 | 100.0% |
| cross_repo_mirror_coverage_oaif | 90 | n/a | n/a |

### Formulas and exclusions

- **requirements_analysis_coverage**: obligations carrying a recorded implementation assessment / controlled obligations (382 requirements + 46 clauses). Exclusions: none. Justification: no exclusions applied.
- **stakeholder_need_traceability**: declared needs referenced by at least one requirement / declared needs. Exclusions: none. Justification: no exclusions applied.
- **obligation_candidate_link_coverage**: obligations carrying a candidate implementation link / controlled obligations. Exclusions: none. Justification: no exclusions applied.
- **architecture_allocation_coverage**: baseline rows carrying an architecture allocation / baseline rows. Exclusions: none. Justification: no exclusions applied.
- **source_realization_traceability**: obligations with at least one candidate source path / controlled obligations. Exclusions: none. Justification: no exclusions applied.
- **unit_selector_traceability**: requirements with at least one explicit unit_test_ids selector (TR-11 census definition) / requirements. Exclusions: none. Justification: no exclusions applied.
- **test_path_traceability**: obligations with at least one candidate test path / controlled obligations (TR-05 census definition). Exclusions: none. Justification: no exclusions applied.
- **executed_verification_coverage**: trace rows recording a verdict other than NOT RUN / trace rows. Exclusions: none. Justification: no exclusions applied.
- **evidence_integrity**: requirements with a formally linked in-tree evidence binding / requirements; the binding source is docs/traceability/evidence/ci-artifact-manifest.json, whose rows are verified against the tracked artifact bytes, and the simulation evidence-claims register carries 0 in-tree bindings. Exclusions: none. Justification: no exclusions applied.
- **in_tree_evidence_binding_coverage**: obligations with a verified in-tree CI-artifact digest binding / controlled obligations (382 requirements + 46 clauses); the manifest attests a binding only for bytes it can re-hash from this tree, so this is 0 until a hosted run retains one. Exclusions: none. Justification: no exclusions applied.
- **integration_verification_coverage**: requirements with recorded integration verification / requirements. Exclusions: none. Justification: no exclusions applied.
- **physical_verification_planning**: HIL-method requirements carrying a recorded deferral / HIL-method requirements (verification method contains HIL). Exclusions: none. Justification: no exclusions applied.
- **unreviewed_blanket_allocations**: requirements whose blanket allocation review is UNREVIEWED / requirements; this is a gap metric, a lower value is better. Exclusions: none. Justification: no exclusions applied.
- **cross_repo_mirror_coverage_studio**: Studio identifiers present in BOTH the ZARC master task register mirror and the pinned external inventory / identifiers in that pinned inventory. Exclusions: ZARC-Studio register is an external repository. Justification: the denominator is the checked-in inventory docs/traceability/inputs/studio-requirement-ids-2026-12-29.json, read from zarc-labs/ZARC-Studio requirements/register.json at 0977a2383800a47db7b4b5ffebf26591d42b8512 (recorded 2026-12-29); the mirror's own row count is no longer divided by itself.
- **cross_repo_mirror_coverage_oaif**: OAIF candidate requirements mirrored as CANDIDATE rows; authoritative total unknown. Exclusions: OAIF authoritative inventory not independently pinned. Justification: mirror count only; coverage unavailable.

## 2. Reconciliation of conflicting census figures

### 2.1 Unlinked-requirement denominators (TR-05 vs TR-11)

- Requirements without any explicit unit selector (TR-11 definition): **48 / 382**.
- Requirements whose candidate link carries no test path at all (TR-05 definition): **4 / 382**.
- The test-path gap is a strict subset of the selector gap: **True**.

Both figures are correct for different questions. The 4-requirement figure counts requirements with no candidate test file linkage at all; the 48-requirement figure counts requirements without a machine-checkable unit selector (unit_test_ids), which also includes requirements whose link carries test paths but no unit selectors. The test-path gap is a strict subset of the selector gap; the master RTM reports both as separate metrics with their own formulas instead of merging them.

### 2.2 native_ecu_fleet (TR-05 vs TR-11)

TR-11 and TR-05 measured different scopes. simulation/virtual-lab/tests/test_native_ecu_fleet.py imports engineering.simulation.native_ecu_fleet directly and runs in the smoke-test virtual-lab loop, so a direct test exists (TR-11: RESOLVED). TR-05's orphan verdict scanned only src/ and tests/ and therefore missed that simulation-tree test (scan-scope artifact). The remaining true fact is that no production caller inside src/ imports the module; it is test-exercised but not production-integrated.

### 2.3 Studio mirror coverage gap (new, for TR-24)

Earlier revisions of the ZARC master task register mirrored only 64 of the 71 Studio requirements (STU-3D-001..007 were absent, verified 2026-12-16 against Studio main c9865d9). At this revision the register history merge (main 057cd992) brought all seven into the mirror. As of 2026-12-29 the equality is re-derived rather than asserted: the pinned inventory above is diffed against the mirror's identifiers in both directions, and the engine fails the run when either direction is non-empty or when the mirror's row count moves away from 71. Measured at the recorded revision: unmirrored 0, mirror-only 0.

## 3. Definition of done (master directive section 23)

| Criterion | Observed |
| --- | --- |
| Baseline approval | PENDING (NONE: no active change request authorizes this approval; issue #345 is closed as completed (2026-12-08T18:41:38Z); approval is blocked on owner action) |
| Requirements fully implemented | 0 |
| Requirements fully verified | 0 |
| Trace rows recording a verdict | 0 |
| Program completion claim supported | no |

The SRS 3.0.0 baseline is DRAFT with approval PENDING (approved_at null; change request NONE: no active change request authorizes this approval; issue #345 is closed as completed (2026-12-08T18:41:38Z); approval is blocked on owner action); 0 of 382 trace rows carry an executed verdict, 0 register rows record implementation_status IMPLEMENTED and 0 record verification_status SOFTWARE_VERIFIED. The generator's own validate() control refuses executed verdicts in trace.csv, so a non-zero count here comes from a caller that bypassed that control and must not be read as acceptance. The program therefore cannot claim completion; physical and independent-review layers remain deferred.

## 4. What this report does not claim

- A link is not a test result, and a test reference is not an executed test.
- Simulated or virtual test paths are never physical verification.
- No requirement here is verified, accepted, or independently reviewed.
- Product acceptance remains `NOT RUN`; physical and independent layers remain
  gated on hardware and a named human signer.
