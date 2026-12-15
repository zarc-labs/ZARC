# Open Automotive Interface Framework (OAIF) read-only observation review

This increment prepares ZARC consumers under #1211 and #1231 without
changing the existing product contract authority or the synthetic
candidate pin in docs/oaif-review-pin.json. The reference is OAIF review
PR #92, commit 0741c52b534628dc2db5bd291031c0db177e5a1f, standalone
workflow run 49544420622 (success). It is not a released or admitted
contract. The profile and validator blob identities are recorded by
the adapter; they identify the inspected upstream source, not a
runtime import or an authentication claim.

| Existing implementation | Review target | Decision |
| --- | --- | --- |
| diagnostic_identity.py | diagnostic-correlation/1 | Read-only metadata projection after existing validation |
| runtime_memory.py | resource-measurement/1 | Supplied samples only; retain sampled coverage and budget outcome |
| host_resources.py | resource-measurement/1 | Pending: distinguish workload time, process lifetime RSS and counter deltas |
| host_domain_observations.py | resource-measurement/1 | Pending: preserve whole-interface/domain scope and counter reset policy |
| diagnostic_collection.py | diagnostic-correlation/1 | Pending: preserve calibration, loss and precedence evidence separately |
| Numeric, lifecycle and provider interfaces | Other draft profiles | Pending exact caller and behavior comparison |

The adapter in src/engineering/simulation/oaif_review.py invokes the
existing source validators. It refuses incompatible identifier and
integer bounds instead of truncating values. Diagnostic records
map VALID to valid and UNKNOWN to unknown. INVALID and HISTORICAL have
no established equivalent and refuse the entire projection. Local
monotonic domains must be separately declared and pinned per observed
source and epoch; domain sharing is not inferred. Missing producers
remain explicit. Source clock synchronization and original reconciliation
are preserved separately in the report. No distributed time ordering
is claimed by this projection.

Memory rows represent supplied samples, never actual target or host
measurement. The sampled maximum, including zero, is available only
when at least one sample exists. No samples produces unavailable with
reason not-observed and no value. Available intervals span actual
first and last sample timestamps, converted exactly from ms to ns;
unavailable rows identify the requested interval. Partial sampling,
capacity and budget outcomes remain in the source summary. This does
not prove a continuous memory maximum or flash/RAM headroom. The
additional epoch declaration is bound to the source input digests.

The review report includes input digests, exact upstream identifiers,
source summaries and explicit non-admission. It is not a replacement
schema or a product wire record. No upstream implementation is copied
or dynamically executed. Existing local semantics and pins remain intact.

## Traceability

- ZARC-SVC-008: diagnostic identity and correlation metadata. Existing
  source validation and new projection tests; distributed correlation
  qualification remains separate (ZARC-CON-032).
- ZARC-RT-012: supplied runtime memory observations as one input to
  laboratory flash/RAM headroom analysis. No headroom acceptance inferred.

Run from the ZARC root with PYTHONPATH=src:.:

    python -m unittest tests.simulation.test_oaif_review -v

These tests exercise local source adapters, not an actual OAIF consumer
cutover. External validation of projected records against exact OAIF
bytes, full consumer interoperability, independent review, rights and an
authorized immutable release remain outstanding. Requirement acceptance
remains NOT RUN.
