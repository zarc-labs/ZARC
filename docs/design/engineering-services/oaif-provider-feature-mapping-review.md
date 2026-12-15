# Exact-digest provider feature mapping — synthetic review

Refs ZARC #1303, OAIF #95, ZARC-INT-001 and ZARC-ADOPT-021.
This offline engineering module composes the existing OAIF dependency
resolver with an explicit one-contract mapping to an existing native
provider profile snapshot. It uses no vehicle, remote provider, network
connection or live service. The mapping is restricted to synthetic review.

Each feature identifier maps to one distinct bit index (0–31); the map
must cover exactly the local mandatory mask. Realized bits must be a
subset, and incomplete realization refuses. The left endpoint derives
from the exact local profile. The independently supplied right endpoint
must agree on contract, revision, semantic digest, representation ID
and digest and every mandatory feature. Local role subset and direction
checks remain additional gates. Only a single selected contract without
dependencies is supported by this bridge. Native version/semantics IDs
are not digests. The caller must independently pin the raw mapping bytes,
and the exact contract/representation bytes must match its SHA-256
fields. A match proves byte consistency, not authenticity, authority,
rights or semantic equivalence.

A successful result is explicitly LOCAL_PREVIEW_INPUT, with a detached
native preview request; this module does not call the native preview
or grant authorization. No automatic migration or production pin change.
The synthetic high-bit fixture exercises unsigned 32-bit mask handling.
The isolated logic campaign passed 62 cases using the exact retrieved
OAIF resolver and placeholder digest strings. The full 69-case Node
campaign then passed on Node 22.16.0 with three reconstructed exact
Git-blob-verified files; only the full-checkout guard was replaced by a
local file reference, while the resolver byte check was retained. The
full checkout command remains NOT RUN. The combined runner additionally
passes the generated synthetic preview request to a fixed-profile C11
probe, and checks identity, role and direction refusals. It preserves
native execution as NOT_RUN in the Node-only report.

    node src/engineering/tooling/verification/check_oaif_provider_mapping.mjs ../OAIF

Use the trusted, clean OAIF #95 checkout at aa953038764687409b049ccb39cabbefcc76cfc5.
Production provider mappings require approved artifacts, reviewed semantics,
role/identity authorization and independent end-to-end native verification.
Requirement acceptance remains NOT RUN.
