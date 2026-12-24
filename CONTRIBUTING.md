# Contributing to ZARC

Use the [active 3.0.0 requirements revision](docs/requirements/README.md) as the source for new work; it is pending approval. Start with the [H0 engineering plan](docs/overview/development-plan.md). Design allocation and traceability follow the [3.0.0 architecture package](docs/architecture/README.md).

- Follow the [terminology standard](docs/standards/terminology.md), [naming conventions](docs/standards/naming-conventions.md) and [glossary](docs/glossary.md) for all paths and content. Review new and changed names across definitions, callers, tests and documentation.
- Record the requirement and scoped clause IDs, the target configuration, the proposed design allocation, and the deciding acceptance criterion.
- Add an independently derived expected result and exercise the applicable normal and refusal paths. Capture the source revision, configuration, fixture, method, result, and limitations.
- Keep source authorization, artifact integrity, and the recipient’s acceptance decision attributable to their respective authorities.
- Record unresolved applicability and unexecuted tests explicitly. Do not copy a result from a different configuration into the new acceptance record.
- Discuss a proposed change to the active requirements before editing them. Follow `ZARC-R3-GV-07`, record impact and the owner decision, and publish an approved amendment as a new immutable baseline.

Target `pre-main` with focused candidate pull requests. Before integration, record the problem or measurable improvement, applicable requirements and design scope, independently derived regression tests, and actual test results (including unexecuted tests). Preserve existing negative-test coverage, verify all renamed paths and workflow callers, and resolve conflicts against current integration without reverting newer work. Do not wait for redundant automatic CI on each feature branch; respect any configured required checks and never interpret queued, skipped, missing or failed checks as passes. Promote the reviewed integrated `pre-main` revision to `main` through one PR. The consolidated main-push workflow executes the existing verification jobs in one run; standalone manual entry points and publication remain available. Review exact-main development evidence separately from recipient acceptance.

What is actually enforced on the platform, measured 2026-12-24: `main` requires one status check context, `Required consolidated verification verdict`, with `strict: true` and `enforce_admins: false`. `pre-main` requires **no** status checks at all — its `required_status_checks.contexts` list is empty — and both repository rulesets, `Protect default branch` and `Immutable release and baseline tags`, are `enforcement: disabled` with no rules attached. The `pre-main` flow above is therefore **advisory, not enforced**: a candidate pull request into `pre-main` can be merged today without any check passing, and "respect any configured required checks" has no configured check to respect on that branch. Never interpret queued, skipped, missing or failed checks as passes is a contributor obligation, not a platform guarantee. Re-measure the current state before relying on it:

```sh
gh api repos/zarc-labs/ZARC/branches/main/protection --jq '{contexts: .required_status_checks.contexts, strict: .required_status_checks.strict, enforce_admins: .enforce_admins.enabled}'
gh api repos/zarc-labs/ZARC/branches/pre-main/protection --jq '.required_status_checks.contexts'
gh api repos/zarc-labs/ZARC/rulesets --jq '.[] | {name, target, enforcement}'
```

Enabling `pre-main` protection, attaching required contexts, or turning ruleset enforcement on is an owner platform decision; this document records the measured state and does not change it.

For repository cleanup, record the purpose of each affected file, the reason for removal or consolidation, the replacement path if any, and the checked callers, imports, build and test dependencies, workflow references, publication links and evidence pins. Keep controlled requirements, published tags, commit history, unique evidence and required test coverage. Do not remove a file merely because its content matches another file or its requirement link is absent. Use the existing [source quality inventory](docs/design/source-quality-verification.md) to detect tracked local outputs and review identical content. Keep generated working outputs in the ignored build directory. Require applicable exact-revision regression results before merging cleanup.

Run the [workspace checks](README.md#verify-the-workspace) before submitting changes. Use [private reporting](SECURITY.md) for suspected vulnerabilities.

Follow the [change and review process](docs/guides/change-and-review-process.md) and [candidate project plan](docs/overview/project-plan.md). The [measurement plan](docs/verification/measurement-plan.md), [qualification plan](docs/verification/qualification-plan.md), [dependency maintenance](docs/guides/dependency-maintenance.md) and [release criteria](docs/verification/release-plan.md) define development controls and outstanding approval boundaries.

## Licensing

Follow [the licensing policy](LICENSING.md). Use Apache-2.0 for eligible new first-party contributions after confirming contribution rights. Retain the applicable licenses and notices for existing and third-party material. Do not change historical or file-specific license grants without individual rights clearance.
