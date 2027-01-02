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

This provides additional partial evidence for WP04, WP05, WP07 and WP09.
No normative contract, controlled acceptance or historical evidence changes.
Local staged regressions: 15 virtual engineering tests and 25 existing OAIF
native tests passed on Python 3.14.10. Full hosted verification remains open.
