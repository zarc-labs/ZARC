# Dependency advisory and support closure


Commit pin: 29ec433b892f657f3f865c4dc6bb74001ece45bf
Status: HOLD; this record is a review procedure, not an advisory scan or a finding of no vulnerabilities. Tracks #372 and ARC-025.

For every resolved component (including transitive Python wheels, native libraries, firmware, SDK bundles, container/OS packages, GitHub Actions and website assets), retain: exact package identity (purl where available), version/digest, configuration, upstream advisory source, distribution advisory source, checked date, applicable advisory identifiers, applicability rationale, upstream support/end date, compensating action, owner and evidence digest. Unknown or unsupported components remain held unless authorized under the release process.

Use upstream security advisories, OSV or GitHub Advisory Database as appropriate, and distribution-specific security trackers for patched packages; use vendor maintenance policies for support status. Do not equate an upstream version match to an applicable vulnerability without distribution context. Review newly published notices, dependency changes and at least every 30 days. Record each approved replacement and rerun affected verification. Feed the separately authenticated records into src/engineering/tooling/dependencies/dependency_review.py; its bounded validation does not replace online or human review.

Exit criteria: exact-revision inventory reconciled, each selected component reviewed, open findings dispositioned by accountable owner, and evidence bound to released artifacts. No scan has been run by this change.
