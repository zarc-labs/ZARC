# Candidate release plan and criteria


Commit pin: 4374ad87738c24f8216bd244f3d8a3011808c131
Status: proposed; no product release authorized. Historical signed requirements release and active pending requirements revision are distinct.

Release owner names scope, product configuration, supported profiles, artifact identities, source and toolchain revisions, support/end-of-life policy, selected requirements/clauses, dependencies, and applicable approval authorities. Quality owner checks all criteria before publishing:
- Approved requirements and architecture for exact scope; authorized disposition of blocking changes, risks, and exclusions.
- Reproducible build and resolved native configuration; artifact digests, build provenance, dependency inventory/SBOM, licensing and generated NOTICE; support and known limitations.
- Exact-revision scoped verification records and independently reviewed acceptance decisions where required; preserve failed, skipped and unsupported results.
- Approved deployment/recovery and selected safety/cybersecurity evidence; no simulated evidence promoted to physical validation.
- Profile declaration accurately reflects supported configurations, referenced results and deviations. C0 declares identity and scope only; no evidence identifiers or verdict.
- Named release authority signs exact package/manifest; immutable release identity and controlled publication. No retroactive reuse of earlier signature.

For a development candidate, publish only scoped development records with draft/pending labels. Release package and tag creation require actual owner authorization and verified exit criteria. Issue #373 tracks the release gate; #318 and #354 track architecture and requirements approval; #319 tracks independent H1 evidence. No release is scheduled or claimed.

## Candidate release evidence index

Prepare one index for each exact release candidate. An empty field or an unavailable artifact is an open item, not an approved exclusion. Record the original result, configuration, responsible authority and immutable evidence location rather than copying a prior release verdict.

| Evidence group | Required reference and decision |
| --- | --- |
| Identity | Source commit, requirements manifest, architecture baseline, configuration digest, artifact inventory and supported profiles |
| Requirements and design | Authenticated approval records for selected scope; requirement and clause worklist; change and risk dispositions |
| Implementation | Exact-revision source-level assessments, component and interface worklists, resolved implementation gaps or authorized exclusions |
| Development verification | Exact-main aggregate, unit execution and coverage, native and virtual workflow results, source-quality review and coding deviations |
| Reproducibility | Independent build inputs and toolchain identities, expected artifact inventory and comparison results |
| Dependencies and distribution | Resolved dependency inventory, provenance, applicable license obligations, NOTICE and support/end-of-life decisions |
| Qualification | Applicable independent, physical, safety and cybersecurity evidence; unsupported or unavailable scope remains open |
| Recipient | Independent H1 results and separate acceptance decision where applicable |
| Publication | Release owner, exact signed manifest, immutable tag, release notes, rollback instructions and approval timestamp |

The index is a preparation work product only. The release owner must verify the evidence and sign the exact manifest before release; the preparer must not manufacture evidence, signature or an external decision. See [implementation assessment](../design/engineering-services/implementation-assessment.md), [qualification](qualification-plan.md), [source quality](../design/source-quality-verification.md) and [integration status](integration-status.md).
