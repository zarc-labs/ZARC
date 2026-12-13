# Native migrated signal decoder generation

Candidate ZARC-SUP-006 and ZARC-ADOPT-044 increment. Re-run the existing
digest-pinned DBC migration before producing deterministic C99 immutable
configuration and a receive-only decoder. The admitted format remains the
standard identifier, little-endian, non-multiplexed integer subset.
The generator preserves the exact affine scale in a signed fixed-point
representation, checks intermediate and final arithmetic bounds for
every possible raw value, rejects unrepresentable scale, and gives
invalid raw values priority over scaled range checks. Exact decimal
migration is isolated from ambient Python precision. Generated values
remain unavailable on invalid raw values, range errors, wrong frame
identity, length or unknown signal. No transmission, freshness, bus
authentication, peer independence, or physical effect is implied.
Host regression compiles and executes the generated C with synthetic
fixtures; full supplier formats, authorized existing peer fixtures,
deployment and independent staged replacement remain open.

The [fixed staged reference migration](signal-migration-correlation.md#fixed-staged-reference-migration-896) exercise now compares three in-process receiver stages with the same logical peer and imported DBC/LDF descriptions. It does not execute this generated C decoder; integrating the native decoder with an independently provisioned virtual peer remains open under #896. The two routes provide distinct candidate evidence, not interchangeable acceptance results.
