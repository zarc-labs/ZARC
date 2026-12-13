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

The [fixed staged reference migration](signal-migration-correlation.md#fixed-staged-reference-migration-896) exercise now compares three in-process receiver stages with the same logical peer and imported DBC/LDF descriptions. The initial reference-only run does not execute the generated C decoder; its new host-compiled replacement mode is described below. Independently provisioned virtual peer execution remains open under #896. The two routes provide distinct candidate evidence, not interchangeable acceptance results.

The [compiled host replacement stage](signal-migration-correlation.md#compiled-host-replacement-stage)
now actually compiles this generated decoder and executes it for the CAN
observations during the fixed baseline/replacement/fallback campaign. This
supersedes the earlier open host-integration step only. Independent virtual
bus, native target, physical and recipient acceptance remain open.
