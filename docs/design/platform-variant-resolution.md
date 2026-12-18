# Normalized host variant resolution

Partial candidate for ZARC-PL-005, ZARC-PL-009, ZARC-ADOPT-036 and ZARC-OUT-006.

The host API engineering.platform.variant_resolution.resolve_variant accepts
zarc.variant-input.v1 with a variant identifier and six revisioned layers:
features, calibration, product_policy, board_wiring, kconfig and devicetree.
The first four own disjoint normalized keys. The last two carry declared
native selections for comparison, never overrides. Conflicts, unallocated
keys, malformed inputs and out-of-budget fields raise field-specific errors.
The resolved document identifies all layer digests, the input digest, the
resolved selections digest and ownership. The Python JSON serialization is
the selected local fingerprint convention, not a cross-language standard.

Run: PYTHONPATH=src python -m unittest discover -s tests/platform -t . -p test_variant_resolution.py

Local fixture evidence: Python 3.13.5, five tests passed in isolation; full
checkout and native builds not run. No native Kconfig/devicetree parser,
automatic extraction, complete key allocation, per-key semantic schema,
native generation, deployment, observed configuration or independent tool
exchange is provided. Empty layers are legal for the selected local fixture.
Input digests identify supplied normalized content, not authenticated
upstream source. Actual native configuration remains authoritative.
Agent 1 retains contract governance; Agent 2 may consume resolved identity
without interpreting it as actual hardware identity; Agent 4 may call the
host API after integration. Agent 5 owns final integration and CI. No
requirement acceptance or production readiness is inferred.

## Selected native Kconfig input generation

`engineering.platform.native_variant.generate_kconfig_fragment` emits a deterministic ASCII Kconfig input fragment from explicitly allocated and normalized Kconfig selections. It supports the existing Boolean, bounded integer and printable string scalar convention, rejects missing, duplicate or invalid symbol allocations and unsupported scalar types, and records the normalized input, resolved selection and output fragment digests. Native Kconfig is still responsible for resolving the final configuration; the existing `resolve_native` reader can reconcile selected actual output values. This addition is an input generator, not a complete devicetree generator, build invocation, build provenance, native qualification or independent acceptance. The earlier paragraph describes the original normalized-only fixture; selected native extraction and fragment generation are now separate candidate functions.

`generate_devicetree_overlay` adds deterministic selected node-label/property overlays for uint32 cells and printable strings, with explicit allocation checks, duplicate-target rejection and output digest manifest. Other value kinds and ambiguous target definitions are refused rather than guessed. Empty selected native layers are valid, but extraction still requires actual nonempty artifact bytes and a complete declared allocation. Native devicetree compilation, binding/schema validation, observed build results, target qualification and acceptance remain NOT RUN.

## Selected two-variant artifact reconciliation

`engineering.platform.native_variant_pair.review_variant_pair` checks two distinct variants with identical selection ownership and an explicit, exact set of changed keys. It regenerates the selected input fragments and overlays, compares their supplied bytes, and reconciles supplied resolved Kconfig/devicetree artifact bytes using the existing native resolver. The result retains per-variant input, selection and artifact digests. This is a bounded offline consistency review; source equivalence, actual build provenance, native compilation, deployment and acceptance remain NOT RUN. The fixture demonstrates an isolated policy delta with unchanged board wiring; it does not certify generic source or actual target builds.
