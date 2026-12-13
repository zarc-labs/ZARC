# Issue #897 — independent synthetic decoding increment

Reuse the existing immutable ReadOnlyUDS fixture and use the separately maintained MIT-licensed udsoncan 1.25.1 decoder (upstream tag v1.25.1; inspected Response.py blob 37ae64abba4156bc3dba597b1fdc064a3b4afb0c and ReadDataByIdentifier.py blob c765179c56e25a6ad7f5c9810025684391967c58). The workflow retains installed package provenance and two fresh-process normalized reports. The description is fixed and versioned, with exact byte values and negative description mismatch.

This is a local offline payload interpretation test. No external addresses or transport access exist in the runner. Unavailable means explicit absent fixture authority, not a physical communication failure. Independent virtual transport, unavailable transport behavior, ODX admission and any DTC mapping remain open. No external ECU, write, programming, security access, conformance or acceptance claim. This increment does not replace the existing local DoIP test or satisfy all #897 criteria.

Run: PYTHONPATH=src python -B tests/simulation/diagnostic_peer_candidate.py after installing the selected optional test-only package. The package is not a product dependency. Actual execution results are retained by the workflow, not assumed by this document.
