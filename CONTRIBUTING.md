# Contributing to ZARC

Use the [active 5.0.0 requirements revision](docs/requirements/5.0.0/README.md) as the source for new work; it is pending approval. Start with the [H0 engineering plan](docs/overview/development-plan.md). Design allocation and traceability follow the [5.0.0 architecture package](docs/architecture/5.0.0/README.md).

- Follow the [terminology standard](docs/standards/terminology.md), [naming conventions](docs/standards/naming-conventions.md) and [glossary](docs/glossary.md) for all paths and content. Review new and changed names across definitions, callers, tests and documentation.
- Record the requirement and scoped clause IDs, the target configuration, the proposed design allocation, and the deciding acceptance criterion.
- Add an independently derived expected result and exercise the applicable normal and refusal paths. Capture the source revision, configuration, fixture, method, result, and limitations.
- Keep source authorization, artifact integrity, and the recipient’s acceptance decision attributable to their respective authorities.
- Record unresolved applicability and unexecuted tests explicitly. Do not copy a result from a different configuration into the new acceptance record.
- Discuss a proposed change to the active requirements before editing them. Follow `ZARC-R3-GV-07`, record impact and the owner decision, and publish an approved amendment as a new immutable baseline.

Before merging a candidate pull request, record the problem or measurable improvement, applicable requirements and design scope, independently derived regression tests, and exact-head CI results. Preserve existing negative-test coverage, verify all renamed paths and workflow callers, and resolve conflicts against current main without reverting newer work. A queued, skipped, missing or failed required check is not a pass. Review development evidence separately from recipient acceptance and run the applicable exact-main verification after integration.

Run the [workspace checks](README.md#verify-the-workspace) before submitting changes. Use [private reporting](SECURITY.md) for suspected vulnerabilities.

Follow the [change and review process](docs/guides/change-and-review-process.md) and [candidate project plan](docs/overview/project-plan.md). The [measurement plan](docs/verification/measurement-plan.md), [qualification plan](docs/verification/qualification-plan.md), [dependency maintenance](docs/guides/dependency-maintenance.md) and [release criteria](docs/verification/release-plan.md) define development controls and outstanding approval boundaries.
