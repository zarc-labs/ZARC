<!-- SPDX-License-Identifier: Apache-2.0 -->
# Flat measurement table and exact descriptive statistics

This increment extends the offline demonstration, not native platform or
physical qualification. `virtual_engineering_analysis` exposes
`export_flat_measurement(document, schemas)` and
`import_flat_measurement(metadata, table, schemas)`. Metadata is a separate
OAIF measurement document header carrying the original semantic library and
timing document; without it the CSV is not a complete measurement artifact.
The ZARC-specific CSV dialect has a version marker followed by a fixed
rectangular header. Text fields retain quoting, Unicode and line endings;
numbers remain exact numerator/denominator strings. Blank numeric fields are
allowed only for unavailable samples. Unavailable reason, frame, units and
references survive admission. No arbitrary vendor CSV, MDF or independent
peer qualification is implied.

`analyze_experiments(project, reference, candidate, mapping, tolerance, schemas)`
computes exact minimum, maximum, mean signed and mean absolute differences,
maximum absolute difference, and inclusive absolute tolerance counts over
paired present samples only. An empty paired set has null statistics, not
zero errors; the existing missing and unavailable counts remain visible.
The supplied tolerance and explicit affine mapping are descriptive assumptions,
not an acceptance decision. The report retains source digests and modes.

## Multi-experiment reference cohort

`assess_reference_cohort(project, reference, candidates, mappings, tolerance,
schemas)` assesses one complete authored baseline against multiple distinct
experiment records. Each complete candidate requires an explicit comparison
mapping; incomplete records carry their original outcome and reason and must
not have a mapping. The new, independent report format retains per-candidate
exact statistics, record identities and provenance modes, counts incomplete
comparisons separately from fully paired comparisons, and reports any paired
out-of-tolerance samples even when other samples are absent. An empty paired
set has unknown tolerance status. The aggregate flag is true only when every
candidate is fully paired and within the declared tolerance. It is not a
qualification decision and does not establish that a run was independently
executed or that all candidates share equivalent experimental conditions.

This adds bounded WP07 repeat-agreement and WP09 failure/completeness evidence
without changing the original single-comparison or lab-bundle formats. A
cohort does not pool samples or infer cross-provider equivalence.
The reference exchange campaign emits `reference-cohort.json` and checks the
independently expected one fully paired candidate within tolerance and eight
not-run platform records. A successful artifact observation does not mean all
cohort experiments were run or within tolerance.

This provides additional partial evidence for WP04, WP05, WP07 and WP09.
No normative contract, controlled acceptance or historical evidence changes.
Local staged regressions: 15 virtual engineering tests and 25 existing OAIF
native tests passed on Python 3.14.10. Full hosted verification remains open.
