# Quality measurement inputs

Candidate MAN.6 (#370) and SUP.1 (#364) increment. Proposed weekly review and review at each integration gate: verification lead collects unit/workflow records; requirements owner checks trace scope; quality lead reviews changes and escalates deterioration. Actual owners and cadence need confirmation.

Use the existing exact-checkout unit execution and aggregate verification reports. Run `python -m engineering.tooling.evidence.quality_measurements --unit unit.json --aggregate aggregate.json --output metrics.json`. Optionally supply `--previous-unit` and `--previous-aggregate` together for a trend. The command records supplied input hashes and refuses mismatched revisions, inconsistent trace results and duplicated identifiers. It reads the controlled populations from each supplied record’s exact local Git revision, verifies the requirements manifest and register blobs, and reports missing and unexpected rows separately.

| Metric | Numerator | Denominator |
| --- | --- | --- |
| Unit pass | PASS outcomes | All recorded outcomes including skips and incomplete |
| Explicit trace | Requirement/clause rows with explicit test selectors | All controlled requirements and clauses at the recorded revision |
| Linked unit pass | Rows with at least one selector and all linked outcomes PASS | All controlled requirements and clauses at the recorded revision |
| Workflow pass | PASS workflows | All expected development workflows at the recorded revision, including missing |

Trend deltas are fractions, not percentages; compare only different revisions with identical manifest, test identities, selector allocation, expected workflow names and recorded unit host identity. This is a conservative structural comparability check, not a guarantee of equivalent workloads. Preserve the baseline reports and record the reason for any scope change. The tool does not approve thresholds, authenticate the observed workloads, infer requirement acceptance or measure structural coverage. Defect density, review effectiveness, requirement volatility and NFR measurements remain explicitly unavailable. NFR evidence needs pinned configuration/workload, units, measurement method and uncertainty; do not infer physical correlation from host tests. No independent audit or release approval is asserted. Run tests with `python -m unittest discover -s tests -t . -p test_quality_measurements.py`.
