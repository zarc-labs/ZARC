# Host evidence integration candidates

Scope: incremental platform work for WP32/40/42/43 and IDC19. No frozen SRS
or shared source changes. The implementation uses existing platform contracts.

- arxml_schema.validate_arxml: actual lxml/libxml2 XSD checking, caller-pinned
  self-contained schema, offline parsing and bounded diagnostics. Tests use
  a synthetic schema, not a normative AUTOSAR release. Includes/imports and
  schema composition are refused. Lawful schema acquisition, release-specific
  validation, semantic checks and native peer exchange remain open.
- native_variant.resolve_native: compare allocated scalar values extracted
  from supplied Zephyr .config and generated devicetree header text against
  the existing variant resolver. Supports selected literal values, not C
  preprocessing or general devicetree interpretation. Missing, duplicate,
  conflicting and unsupported values are refused. Test artifacts are synthetic;
  build provenance, actual Zephyr builds and native generation remain open.
- dependency_inventory.inspect_installed: actual importlib.metadata discovery
  for caller-selected Python package pins. Records declared Requires-Dist and
  METADATA text fingerprints; missing, version-mismatched or ambiguous
  distributions hold. Not a complete SBOM or a wheel integrity check.
  Transitive resolution, non-Python dependencies, artifact provenance and
  license review remain open.
- campaign_journal: write a synthetic checkpoint in a trusted local directory
  using atomic replacement, file fsync and POSIX directory fsync. Restore only
  with independently retained expected digest; verify plan, signatures and
  replay previous steps before continuation. No physical firmware writes.
  Requires caller-managed trusted digest storage and serialized writes.
  Actual power-loss behavior, durable boot rollback and anti-rollback
  hardware are not verified.

## Test evidence

Actual isolated Python 3.13.5 tests: 15/15 passed, zero skipped or failed.
lxml 6.1.1 and cryptography 46.0.4 were installed; both selected pin checks
passed against the actual local environment. Test log SHA256
7b5e526ddcaf007dd1bf42b87eab48dce8c8e6a4a508945c6478ed9614eeb85a.
The prior variant resolver and signed campaign plus four exact-main update
dependencies matched their existing Git blob identities. Optional dependency
tests explicitly skip if the relevant runtime is unavailable; a skipped
test is not evidence of conformance.

Run from integrated checkout with dependencies installed:
PYTHONPATH=src python -m unittest tests.platform.test_arxml_schema tests.platform.test_native_variant tests.platform.test_dependency_inventory tests.platform.test_campaign_journal

Full checkout and native tooling unavailable in this execution. Integration
and required CI remain with Agent 5; no independent approval or acceptance.
