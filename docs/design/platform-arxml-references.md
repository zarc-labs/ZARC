# Selected ARXML reference inventory

Partial WP32/WP40, IDC19 artifact interoperability contribution.
The host API engineering.platform.arxml_references.inspect_references
reuses arxml_inventory to index package-level paths across up to 16 local
documents. Shared package fragments are allowed; duplicate element paths
are refused. Source hashes and source IDs are retained. The bounded scan
checks literal absolute path references in the r4.0 namespace with tags
ending in -REF or -TREF and exact DEST-to-target-tag matching. Unresolved
paths, unsupported targets, malformed references and mismatched or
unsupported DEST values hold the scoped result. No references yields NOT RUN.

Run: PYTHONPATH=src python -m unittest discover -s tests/platform -t . -p test_arxml_references.py

Five isolated fixture tests passed (Python 3.13.5) using the exact main
arxml_inventory.py blob 9f7ad98b39d439ac7cd3b20b964683e3beda385e.
The synthetic snippets are not XSD-validated. This is not an AUTOSAR
metamodel implementation, schema validator, schema-release discriminator,
full reference scanner, semantic import/export or native peer. Nested
named elements, abstract DEST types, relative references, variants,
instance references and foreign namespaces are outside the selected check.
A literal reference PASS is not a document-conformance result. XSD and
native independent validation remain NOT RUN; no acceptance claim.
