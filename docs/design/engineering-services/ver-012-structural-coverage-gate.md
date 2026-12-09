# ZARC-VER-012 — scoped structural coverage reconciliation

The controlled requirement calls for structural coverage at the allocated assurance level, including justified unreachable code and reviewed exclusions. The existing CI aggregate development coverage threshold is not an assurance verdict.

The candidate `src/engineering/tooling/verification/structural_coverage_gate.py` evaluates Python statement coverage JSON against a separately pinned plan. The caller supplies the expected source revision and canonical plan SHA-256; the plan records the requirement manifest, configuration, build, execution and coverage identities, assurance level, and per-file threshold and reviewed exclusions. Coverage files use the coverage.py `executed_lines`, `missing_lines` and `excluded_lines` inventories. Exclusions specify line, kind, rationale, reviewer and review digest. Overlapping inventories, mismatched pins, invalid review references or wrong exclusion kinds are refused. Missing files, unreviewed deficits, failed execution, empty measurable scope and threshold shortfalls block the development verdict. The output retains exclusions and unresolved lines.

Call `evaluate(plan, execution, coverage, expected_plan_sha256=..., expected_source_commit=...)` with actual retained records. Run regression tests from repository root with `python -m unittest tests.test_structural_coverage_gate -v`.

This increment is a pure evaluator, not yet wired to an approved configuration plan or mandatory gate. Scope completeness, actual build/artifact provenance, review authenticity, native/branch/MC/DC coverage as allocated and independent approval must be established separately. Acceptance remains NOT RUN.
