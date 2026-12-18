# AI-assisted development provenance and assurance


Commit pin: df7c263b2b9034be57f1f8bad57f4ca33c3ba74a
Status: candidate project disclosure for maintainer review. Evidence cut-off:
[7bc2b86fce3fa789711f2bf3f7fc6022f53f81fa](https://github.com/zarc-labs/ZARC/commit/7bc2b86fce3fa789711f2bf3f7fc6022f53f81fa),
2026-12-10. This is not a complete authorship audit or an acceptance decision.

## Disclosure

ZARC uses AI assistance in requirements analysis, architecture preparation,
software development, tests, documentation and engineering review. The
architecture records this explicitly in [ARC-015](../architecture/5.0.0/15-ai.md)
and labels its [review campaign](../architecture/5.0.0/review/README.md)
AI-assisted rather than independent. AI may prepare or assess a candidate;
it cannot authorize release, grant engineering acceptance or substitute for
a qualified independent reviewer. Accountable decisions remain with the
roles described in [governance](../../GOVERNANCE.md).

The degree of AI participation in the historical tree has not been
reconciled at artifact level. No percentage of human authorship or AI use
is claimed. Commit attribution alone does not establish who wrote a change,
whether an AI tool contributed, or whether all incorporated material is
lawfully redistributable.

## Provenance classification

Apply the following categories to an identified artifact or contribution,
not automatically to an entire file or its unrelated history.

| Category | Minimum recorded basis |
| --- | --- |
| HUMAN_AUTHORED | An attributable human declaration or equivalent authorized record that identifies the contribution and distinguishes any AI assistance. |
| AI_ASSISTED | An attributable record of AI participation; identify the bounded contribution, the accountable human review and the verified result separately. |
| THIRD_PARTY | Identified upstream source or supplier, immutable revision or content digest, applicable terms and redistribution disposition. |
| UNKNOWN | Evidence is absent, insufficient or contradictory; record the gap and do not infer origin. |

License disposition is recorded separately from authorship. Unknown origin
or unresolved rights must remain visible and be evaluated before a
redistribution or eligibility claim is made. Do not equate an SPDX marker
with proof of authorship or the completeness of third-party terms.

## Initial evidence inventory

These are deliberately bounded observations of the pinned cut-off, not
exhaustive provenance classifications.

| Scope | Recorded observation | Evidence identity or remaining gap |
| --- | --- | --- |
| Architecture package and review | AI-assisted preparation and candidate review are explicitly disclosed. | ARC-015 blob a136a8df82b94e7e6de23541cd2ea58e8b711c7c; review README blob 8adf8784a1bd87363d7b2d7a55d036ecabd14b66. Individual contribution history remains to be reconciled. |
| Requirements | Exact draft approval state is recorded; authorship of individual entries is not established by the approval record. | [Approval record](../requirements/5.0.0/approval.json), blob caf64f6261756d0e332fe61703adc0c9655809bd: PENDING, signature null, acceptance NOT RUN. |
| Native test portability correction | The three platform-guard changes in [PR #880](https://github.com/zarc-labs/ZARC/pull/880) were AI-assisted in this engineering session. | Contribution commit b933c74f4429db5009136b7e27bc90e77df86d8a; merged test blob d41c67a9d5fe2aee8594b091edf299259761de61. This does not classify the rest of the test file. |
| Vendored visualization dependency | A third-party license notice identifies the three.js authors and MIT terms for covered material. | [Retained notice](../../website/vendor/three-license.txt), blob d07e209686512b9ac93d7df5481a4a6f622093e7. Exact vendored version, upstream identity and release redistribution disposition remain subject to the dependency review. |
| Other source, documentation and tests | Artifact-level origin remains UNKNOWN unless an attributable record establishes a more precise classification. | Reconcile existing source and documentation audit records; do not infer from Git author names or the existence of tests. |

## Assurance and limits

- [Issue #826](https://github.com/zarc-labs/ZARC/issues/826) tracks the complete
  source and documentation review; [issue #825](https://github.com/zarc-labs/ZARC/issues/825)
  retains historical reconciliation. Neither a candidate link nor a reviewed
  subset establishes whole-tree review.
- [Issue #823](https://github.com/zarc-labs/ZARC/issues/823) tracks the 426
  requirement and clause assessment records. A test path or a workflow
  assignment is not an execution result.
- [Issue #824](https://github.com/zarc-labs/ZARC/issues/824) tracks the 27
  mandatory development workflow gates. Use the exact source revision,
  workflow identity, run attempt and result; successful prior-revision
  checks are not a current-revision verdict. See the [integration status](integration-status.md).
- [Issue #822](https://github.com/zarc-labs/ZARC/issues/822) tracks independent
  architecture review. The [reviewer declaration](../architecture/5.0.0/review/independence-declaration.md)
  is unsigned. Do not substitute AI review or a maintainer decision.
- For PR #880, hosted native GCC, Clang and simulator jobs passed in
  [run 48660332075](https://github.com/zarc-labs/ZARC/actions/runs/48660332075).
  Those results do not independently establish native Windows execution,
  physical qualification or product acceptance. Report negative results and
  skipped or unavailable evidence alongside passing observations.

The project does not claim certification, complete security assurance,
independent product acceptance, human-only authorship or grant eligibility.
Physical tests and external decisions require their own authorized evidence.

## Maintenance procedure

For each new or changed contribution, retain its exact revision and artifact
identity, scope of origin declaration, applicable terms and reviewer
disposition in the existing change or audit record. Link the relevant
requirement, positive and negative test results, and remaining gaps.
Where a declaration is not available, keep UNKNOWN and identify the
accountable follow-up. Preserve earlier evidence; corrections are new
records with their rationale, not retrospective replacements.

Before a release or external funding representation, reconcile the
disclosure against the exact released tree, provenance and dependency
records, source review, actual gate verdicts and independent decisions.
The maintainer must review the revised disclosure. Funding-specific
authorship or eligibility determinations belong to
[issue #851](https://github.com/zarc-labs/ZARC/issues/851) and are not inferred
from this project disclosure.

Public records must not expose private prompts, credentials, personal
correspondence or confidential data. Retain authorized evidence privately
where required, with an appropriate public reference and scope limitation.

## Outstanding work

The comprehensive artifact-level inventory, origin and licensing
reconciliation, accountable review and publication approval remain open
under [issue #864](https://github.com/zarc-labs/ZARC/issues/864). This
candidate supplies a project-level disclosure, classification rules and
maintenance procedure without asserting that those remaining activities
have been completed.
