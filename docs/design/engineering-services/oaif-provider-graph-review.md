# Multi-contract provider dependency graph — synthetic review

Refs ZARC #1305 and OAIF #95. Reuses the existing one-contract feature
mapping validator and the pinned OAIF dependency resolver. Each graph
contains one to four distinct contract mappings, one fixed revision per
contract, and distinct native peer/version profiles. No automatic migration,
revision alternatives, transport or live provider connection is introduced.

Every local mapping must pass the existing exact-profile, complete feature,
all-role and direction gates, including mappings outside the selected root
closure. The actual two-endpoint graph resolution follows unconditional and
feature-triggered dependencies, rejects incompatible or cyclic selected graphs
and honors the existing bounded search limit. All mapped features are
mandatory in this bridge; optional feature negotiation is not introduced.
The result is a detached, dependency-first list of preview requests, not
an executable activation plan. No partial native request list is returned
on refusal. The selected closure and active dependency constraints are
rechecked against the resolver output. A separately supplied SHA-256 pin
and exact synthetic artifact bytes are required by the byte-verifying entry
point. Matching hashes do not establish authenticity or rights.

The synthetic diamond graph campaign covers every nonempty root subset,
dependency-first ordering, high-bit capabilities, missing dependencies,
identity and feature mismatches, local restrictions, cycles, bounds and
mutation isolation. 49 logic cases passed in isolated JavaScript
using retrieved upstream and single-contract code with placeholder digests.
The exact checkout Node runner additionally exercises seven byte-verification
cases; the complete Node run is NOT RUN at preparation.

    node src/engineering/tooling/verification/check_oaif_provider_graph.mjs ../OAIF

The trusted OAIF peer must be aa953038764687409b049ccb39cabbefcc76cfc5. Native multi-profile
execution, real provider identity, arbitrary dependency/revision mappings,
full consumer regression and independent qualification remain outstanding.
No production pin, authorization, requirement acceptance or release changes.
