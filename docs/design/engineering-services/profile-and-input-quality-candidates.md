# Profile ownership and inference input quality candidates

Status: candidate development, acceptance NOT RUN. These two bounded checks do not change the controlled requirements, profile definitions or deployment authority.

## ZARC-PRF-001: candidate ownership catalog

The caller supplies the controlled requirement ID inventory and allowed profile identities, not inferred ownership from overlapping applicability text. The candidate catalog uses schema identity `zarc.profile-ownership/1` and an explicit numeric version. Each profile declares unique required and optional requirement IDs, dependencies, candidate configuration identities, C0 and an empty evidence identifier list. Required and optional lists together partition the supplied requirement inventory. Core is explicitly declared and independent of optional profiles. Unknown profiles, unknown requirements, duplicate ownership, missing assignments, missing dependency declarations and cycles are refused. The deterministic order is a declaration consistency result, not a deployment order.

The implementation is `src/engineering/services/profile_ownership.py`; the tests use an authored three-requirement inventory. Actual ownership for the 380 requirements requires an approved catalog and schema, review against the controlled SRS and integration into the release build. Do not invent an owning profile for overlapping obligations. Candidate configuration identities are not claims of support. No higher conformance or release authorization is generated.

## ZARC-ADOPT-058: synthetic input metadata quality

The caller provides a bounded per-feature policy with declared source, unit, preprocessing digest, age and value limits. Observations must match the declared metadata and a common caller-declared logical clock. Missing, stale, future-dated, mismatched, invalid, unavailable or out-of-range observations produce an explicit unavailable quality and reasons. The result reports the declared provenance, unit, preprocessing identity and age without running inference. Unknown feature inventory and invalid policy are refused.

The implementation is `src/engineering/platform/inference_input_quality.py`; the tests exercise benign authored fixtures and boundary cases. Actual source authentication, clock synchronization, approved feature policy, integration with the selected model and target resource budgets remain open. No control, inference execution, deployment or acceptance authority is granted.

## Reproduction

From a clean full checkout:

```sh
PYTHONPATH=src:. python -m unittest -v tests.engineering_services.test_profile_ownership tests.platform.test_inference_input_quality
```

Record the exact revision, environment, actual test outcomes and limitations. These commands do not execute physical or independent qualification.
