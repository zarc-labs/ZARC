# OAIF 2.0.0 — controlled design baseline

**Decision:** Owner-directed freeze of the complete clean-sheet review candidate, 2026-12-19. This is a fixed engineering reference point, **not an approved normative standard or production release**. No legacy support is required. Previous Git history remains intact.

> As easy to understand as a datasheet, as easy to edit as a configuration file, as precise as an engineering standard, and as portable as an open interface.
>
> Simple by default. Powerful when needed. Extensible by design. Independent forever.

## What is frozen

- One semantic contract, expressed in controlled YAML for people and deterministic JSON for machines; profiles and composition express specialized needs.
- Specifications, all schemas and profile definitions, reference authoring checker, examples, binding catalog, requirements and verification trace, dependencies, tests, and governance.
- Every tracked artifact is pinned by path, byte size and SHA-256 in [baseline-2.0.0.json](baseline-2.0.0.json). The manifest excludes itself; the exact Git commit/tree pins the manifest. The manifest is an integrity record, not a signature, and must be obtained from a trusted revision. CI verifies the full tracked file inventory and all hashes. Run `python -m oaif baseline-verify` to check the artifact bytes offline.
- Prior hosted CI evidence: 83 passing tests on input revision `0ba23e3cd3ebc0c19d977a0f68136360b3fefd78`. The freeze revision requires its own CI result; the prior run cannot attest to later changes.

## What is not frozen as qualified

| Scope | Status |
| --- | --- |
| Representative binding targets | 103 |
| Reference slices | 48 (15 wire, 8 model, 25 native) |
| Targets without executable reference slices | 55 |
| Independently fully qualified targets | 0 |
| Normative admission, rights, independent implementation, external/hardware/production qualification | Blocked or not run |
| Release and downstream consumer cutover | Not authorized |

Future compatibility is an extensibility obligation, not a claim that unknown standards can be mapped without assessment. A data slice is not equivalence of units, optional availability, behavior, lifecycle, authorization, timing, security, or safety. A native stack exercise is not system or device qualification. AI, robotic, deterministic, high-performance, embedded and connected profiles require target-specific requirements and proof.

## Remaining qualification

Use `python -m oaif binding-catalog --remaining` for the target-specific residual work. Use the evidence-intake workflow for every candidate binding. Evidence intake currently admits PASS, FAIL, NOT_RUN only; conditional not-applicable judgments require separate approved review policy. File intake fails closed on platforms without no-follow support. Independent evidence review, rights clearance, approved native and device environments, and appropriate performance, safety and security assessments are required before promotion. Consumer use in ZARC or other projects is not authorized by this freeze.

No blanket claim of complete world coverage, proprietary OEM compatibility, or future conformance is made. The representative catalog is not an exhaustive registry of worldwide standards or OEM interfaces.

## Change control

Do not silently edit the frozen candidate. Proposed corrections or new qualifications must identify the frozen revision, document impact and evidence, regenerate the manifest in a reviewed change, and produce a newly identifiable candidate revision with successful CI. Once a normative version is published, changes require a new version. Release authorization and any signed approval remain independent gates; a candidate freeze does not grant them.
