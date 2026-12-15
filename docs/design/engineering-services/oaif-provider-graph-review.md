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

The trusted OAIF peer must be aa953038764687409b049ccb39cabbefcc76cfc5. Actual simultaneous multi-provider
execution, real provider identity, arbitrary dependency/revision mappings,
full consumer regression and independent qualification remain outstanding.
No production pin, authorization, requirement acceptance or release changes.

## Isolated committed-source replay

The 49 logic cases were run a second time against the committed
graph module (Git blob 74b651b48955e0eac3721a4f40e63a046770412c)
and campaign (d2fbcc4774421a295c84441062293b9500a9ebf1), together
with the existing single-contract mapping
(f3d7ebef66ae62751ca5c8176086bb0533448c52) and the OAIF resolver
(e6b1d566ea4eeb650b9927ca114dd3875204da77). All passed.
This was isolated JavaScript execution with placeholder digests, not
an exact-byte SHA-256, full Node CLI, native handoff or checkout run.
The combined runner now requires both the 49 logic cases and seven
byte cases to pass; those seven byte cases were NOT RUN at that stage; the subsequent isolated exact-byte run is recorded below.

## Exact-byte and native handoff verification

The Node 22.16.0 campaign passed all 56 cases (49 logic plus seven
real SHA-256/UTF-8/inventory checks) with four Git-blob-verified
JavaScript files. The full-checkout guard alone was replaced by a
local resolver path; the resolver byte check was retained. Synthetic
graph SHA-256: 5bceebc5343afc1adee186cf82e287cab6b59141dfbbb083d951201f62b590d3.

The pinned graph emits plans for all 15 nonempty root subsets, with
42 selected contract rows in total. The Python native campaign checks
each closure and dependency order against the independent fixed
fixture and passes each detached request to the C11 probe, along
with identity, role and direction refusal variants. Each variant is
evaluated against unlinked, previously linked to another profile,
and explicitly lost synthetic binding states. The probe checks all
original struct bytes remain unchanged. GCC and Clang each passed
504 preview evaluations with strict warnings and UBSan (1,008 total).
The underlying six native source/header blobs match the earlier
compatibility campaign. The final Node runner, native probe and Python
driver were authored and executed locally; their source identities
are checked on GitHub readback.

The native binding represents only one active profile at a time.
These are independent previews, not simultaneous multi-provider
activation or a transaction. No authorization, native runtime API,
actual dependency mapping or production pin changes. Full checkout,
browser, requirement acceptance and independent qualification remain
NOT RUN.
