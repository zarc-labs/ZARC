# Provider interoperability compatibility review

Review only. ZARC pre-main 3cad0ff986021a4b5589db3f9db37ba283847c04, interop_profile.c blob
0f02b37631ae62a925125df318f0f6cd67e88a5c; OAIF review
0741c52b534628dc2db5bd291031c0db177e5a1f, negotiated.py blob
a38568ac3cfc23d6eda9efc646988c120a12ee16. ZARC-INT-001 and
ZARC-ADOPT-021 remain candidate requirements.

Native admission checks a peer/version, one role predicate and realized
mandatory bitmask. It does not negotiate two endpoints or verify a
semantic artifact digest. The OAIF review negotiator compares exact
revision/digest, mutual representations and mandatory features. Numeric
native version and semantics identifiers are not immutable digests;
a reviewed mapping and verified bytes are required before equivalence.
Native direction and role authorization remain additional local gates.
The role predicate tests nonzero intersection, not every bit in a
multi-role request; this review only tests single-role requests.
A refused new native admission can leave an older link active. Link
loss is explicit and recovery is a new local admission. No implicit
retry, rebind, provider execution or authorization is added.

The new native test checks missing mandatory features, unpublished
version, denied role, wrong direction and unchanged output limit,
retention of the old link, loss and successful readmission. These are
characterization checks, not a claim of OAIF endpoint negotiation.
Run the existing interop profile test target. Exact release identities,
two-endpoint feature/representation negotiation, real provider transport,
independent verification and product acceptance remain outstanding.
