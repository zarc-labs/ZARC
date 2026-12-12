# Configuration-bound assurance evidence packs

Candidate scope: ZARC-EVD-003 and independently scoped ZARC-EVD-003.1.

The host engineering API `engineering.services.profile_evidence.build` derives
one checklist per explicitly selected assurance domain from a caller-pinned
configuration. Safety and security have separate work-product inventories,
owner/gate allocations and findings. Common evidence may reference the same
content digest, but each domain requires a separate result and finding.

An empty domain selection produces no pack and no inferred certification.
Missing items retain their assigned owner and due gate. Wrong configuration,
revision, digest, duplicate work product or evidence outside the selected
domain is refused. Artifact inventory and byte counts are bounded. Source
failure remains HOLD; source PASS means REVIEW_REQUIRED, not approval.

The returned digest binds the generated checklist and its declared findings.
It does not authenticate the evidence producer, establish actual independence,
validate the substantive safety case or TARA, or attest to compliance. Use
the separately allocated qualification review and signed-evidence process
with externally trusted pins and accountable human reviewers. Product
acceptance remains NOT RUN.

Run the scoped host regressions:
`PYTHONPATH=src:. python -m unittest tests.engineering_services.test_profile_evidence -v`.
The four tests exercise all four selections, shared-artifact separation,
determinism, missing work products, and malformed or out-of-scope evidence.
They are synthetic contract tests, not independent product qualification.

## CR-009 owner direction

The [evidence scope direction](../governance/cr-009-evidence-scope-direction.json) confirms shared evidence infrastructure with independent safety and security selection and conclusions. The existing four-selection pack builder is the candidate implementation route. Other evidence families follow their own applicable requirements; they are not added as mandatory EVD-003 domains. Product-level responsibility does not remove allocated platform work products. CR-009 remains open pending detailed review and evidence.
