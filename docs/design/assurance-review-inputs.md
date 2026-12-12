# Configuration-bound assurance review inputs

Candidate host engineering support for ZARC-ADOPT-033, ZARC-ENG-036 and
ZARC-ASR-009. The `engineering.services.assurance_review.build` API binds a
caller-owned selected inventory and review records to an exact configuration
digest and source revision. It resolves bounded evidence bytes by SHA-256.

- Tools: record version and artifact identity, impact and detection assumptions,
  qualification rationale, and assessment/validation evidence. Failed or missing
  required validation, undetermined decisions and unsupported no-qualification
  claims remain on HOLD.
- Sensing, perception and judgment-dependent functions: record operating-domain
  and insufficiency assumptions, foreseeable misuse applicability/rationale,
  interface and diagnostic evidence, and unresolved risks.
- Lifecycle items: enumerate reset, startup, update and shutdown independently,
  with allocated hazard analysis, fault response and unresolved risks.

Missing records retain owners and due gates. Empty inventories explicitly report
NO_SCOPE_DECLARED rather than approved non-applicability. Supplied evidence is
checked for integrity, not its substantive sufficiency or authenticity. Even a
complete candidate returns REVIEW_REQUIRED, independent review NOT RUN, and
acceptance NOT RUN. The tool does not calculate an ISO tool-confidence level,
certify safety, authorize a vehicle function, or prove inventory completeness.
Accountable product owners and qualified reviewers must establish the actual
scope, decisions, selected standard edition, risks, and evidence acceptance.

Run the synthetic host regressions:
`PYTHONPATH=src:. python -m unittest tests.engineering_services.test_assurance_review -v`.
