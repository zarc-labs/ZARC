# OAIF contract architecture

OAIF has one responsibility: define portable interface contracts and the offline artifacts needed to
review them. The repository has no runtime architecture and makes no deployment or product claim.

## Contract layers

1. `schemas/` defines structural document shapes.
2. `specification/` defines normative semantic meaning.
3. `bindings/` defines declarative wire mappings and their limits.
4. `conformance/` provides portable vectors for the OAIF representation.
5. `governance/` records the contract release boundary and frozen inventory.

The layers are independent of middleware, operating systems, devices, suppliers and customer products.
A realization may consume these contracts, but its implementation and qualification belong outside OAIF.

## Verification boundary

The pinned OAIF-verification project owns executable validators, authoring commands and regression tests. Paths to these modules refer to its edition5 directory.

## Evidence boundary

Repository checks establish only properties of committed OAIF artifacts. They may establish that a
document validates, a vector matches, a catalog is internally consistent, or a baseline is unchanged.
They cannot establish runtime behavior, native binding support, protocol compatibility, safety,
security, legal rights, independent review or product acceptance.
