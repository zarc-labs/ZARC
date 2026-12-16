# ZARC-VER-011: scoped test-category review

The software review gate reuses the generated implementation register and
the existing exact-revision unit execution reconciliation. For the selected
configuration, supply a separately retained canonical plan digest, profile,
configuration digest, source commit, and requirements manifest digest.
The plan schema is zarc.test-category-plan/1. Its rows contain requirement_id,
applicability (APPLICABLE, NOT_APPLICABLE or UNRESOLVED), owner, rationale,
approval_sha256 (null for unresolved), and categories. Each applicable
row has positive, negative and boundary categories, each with a test_ids
list of explicitly linked selectors and a null waiver, or an empty list
and a waiver containing reviewer, basis and approval_sha256.

Run from the clean full checkout:

    python -m engineering.tooling.verification.test_category_gate --execution build/coverage/test-execution.json --plan build/category-plan.json --plan-sha256 <canonical-plan-sha256> --out build/category-review.json

The gate emits per-ID criteria, profile, configuration, category verdict,
exact test outcome and execution-derived evidence identity. Missing rows,
categories or execution, nonpassing tests and unresolved applicability
block the development gate. Clause evidence is not inherited. Approval
references must be supplied by the responsible authority; this command
does not authenticate approval signatures, execution authorship or semantic
test coverage, and consumes trusted execution records. No actual approved
configuration plan is supplied by the candidate; native/workflow cases and
independent approval remain separate. Product acceptance remains NOT RUN.
