<!-- SPDX-License-Identifier: Apache-2.0 -->
# Static OpenDRIVE fragment and technology coverage

## OpenDRIVE 1.8.1 static fragment

The new `virtual_engineering_planview` module imports and exports a bounded
`planView` XML fragment containing straight-line `geometry` elements only.
It follows the public specification's straight-line element shape:
https://publications.pages.asam.net/standards/ASAM_OpenDRIVE/ASAM_OpenDRIVE_Specification/v1.8.1/specification/09_geometries/09_03_straight_line.html .
The fragment does not carry an edition header; callers must state edition
1.8.1. The five decimal fields are normalized without floating-point rounding,
with metre and radian units and exact ordered distance/length checks. Decimal
lexical spelling and XML whitespace are normalized. Spatial continuity is
not assessed. Complete road documents, lanes, junctions, curved geometry,
runtime navigation and scenario behavior are excluded. This is not normative
schema conformance or independent tool interoperability.

## Technology coverage catalogue

`virtual_engineering_technology.technology_coverage` and its JSON export
record 16 platform rows and 23 artifact rows from the requested technology
matrix. The reviewed source baseline is the prior candidate
`f04a130d0e7d1603c1622de7efdf4079deb76904`. The current static plan-view
test is additional local evidence. Source-present is distinct from observed
test evidence; declared is distinct from implemented; unknown versions are
null, not fabricated. Every row states a bounded scope and next evidence
needed. Independent qualification and consolidated verification are not
inferred from source presence or these catalogue records.

This increment provides partial implementation evidence for WP15 and WP19,
not closure of the complete WP11-WP20 technology qualification programme.
No frozen OAIF contract, controlled acceptance or historical evidence changes.

## Local results

31 virtual engineering tests and 25 existing OAIF native tests passed on the
staged Python 3.14.10 host. Five new tests cover exact fragment round trip,
unsupported constructs, distance ordering, explicit spatial nonqualification,
and the complete requested technology inventory. Hosted consolidated
verification remains outstanding.
