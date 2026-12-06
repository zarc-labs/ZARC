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

Run: PYTHONPATH=src python -m unittest discover -s tests/platform -p test_variant_resolution.py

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
