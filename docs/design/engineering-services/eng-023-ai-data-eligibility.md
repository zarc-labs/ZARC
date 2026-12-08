# ZARC-ENG-023 — external AI data eligibility

The existing advisory policy service now includes a local preflight function
for a versioned external AI tool, allowed purposes and processing locations,
data classifications, retention, training and allocated reviewer identities.
It accepts only metadata: artifact ID, digest, owner and classification, never
artifact contents. Policy, request and accountable review are separately
digest-pinned. A changed artifact or request invalidates the existing review.
Restricted and unallocated data are excluded and hold the entire request;
the caller must create a new scoped request and obtain a new review rather
than silently omit or transmit items. Expired, missing, denied or self-review
decisions hold the request.

ELIGIBLE_FOR_AUTHORIZED_REVIEW is not permission to transmit. Caller must
authenticate policy and review authority, confirm actual provider settings,
processing location, contractual confidentiality and source classifications.
No external AI tool or transfer is invoked; no physical device required.
Product acceptance remains NOT RUN.

Run: PYTHONPATH=src:. python -m unittest tests.engineering_services.test_ai_data_eligibility -v
