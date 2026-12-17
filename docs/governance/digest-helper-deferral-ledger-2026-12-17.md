# Digest-helper deferral ledger (ZL-2 / TR-24 residual)

Date: 2026-12-17. Status: hygiene ledger — records where and why inline
`sha256(json.dumps(...))` digest sites were **deliberately not migrated** to the
canonical helper during the 2026-12-17 single-sourcing wave (commit `f40c76d4`,
TR-23 ZL-2, merged via `68ba9f15`). Until now these reasons existed only in the
migration commit message; this ledger is the in-repo record (TR-24 carry-forward
action 2).

## Canonical helper

`src/engineering/local_exchange/serialization.py`:

- `canonical_bytes(value)` (:17) — `json.dumps(value, sort_keys=True,
  separators=(",", ":"), ensure_ascii=False, allow_nan=False)` encoded UTF-8.
- `sha256_object(value)` — SHA-256 hex digest over `canonical_bytes`.

Twelve modules whose inline arguments already matched the canonical encoding
exactly, or differed only by the absent `allow_nan=False` flag (which cannot
change the digest of any finite JSON value), were migrated to `sha256_object`.
Digest preservation was verified empirically (byte-for-byte agreement on ASCII,
non-ASCII, nested and float inputs for every migrated site). No assessment pin,
drift ledger or sealed record was touched.

## Deferred sites (14 in `src/`)

Migration of these sites would change digests for inputs that exercise the
difference (non-ASCII content, non-default separators, missing key sorting, or
NaN/Infinity acceptance), so any digest, evidence blob, manifest or pin computed
with the inline encoding would no longer reproduce. They stay inline until a
migration wave can recompute and re-pin every dependent.

| # | Site | Inline arguments | Difference vs canonical | Deferral reason |
|---|------|------------------|-------------------------|-----------------|
| 1 | `src/engineering/platform/capability_discovery.py:99` | `sort_keys=True` | default separators, default `ensure_ascii=True`, `allow_nan` absent | Non-canonical separators and escaping; digest would change |
| 2 | `src/engineering/platform/chain_budget.py:135` | `sort_keys=True, separators=(',',':')` | default `ensure_ascii=True`, `allow_nan` absent | Non-ASCII inputs escape differently; digest would change |
| 3 | `src/engineering/platform/processor_domains.py:107` | `sort_keys=True, separators=(',',':')` | default `ensure_ascii=True`, `allow_nan` absent | Same as #2 |
| 4 | `src/engineering/platform/signed_campaign.py:64` | `sort_keys=True, separators=(',',':')` | default `ensure_ascii=True`, `allow_nan` absent | Same as #2 |
| 5 | `src/engineering/platform/vhal_stream.py:38` | `sort_keys=True, separators=(',',':'), allow_nan=False` | default `ensure_ascii=True` | Same as #2 |
| 6 | `src/engineering/platform/virtual_mobility.py:8` | `sort_keys=True, separators=(',',':'), allow_nan=False` | default `ensure_ascii=True` | Same as #2 |
| 7 | `src/engineering/services/maintenance_turnaround.py:34` | `sort_keys=True, separators=(',',':'), allow_nan=False` | default `ensure_ascii=True` | Same as #2 |
| 8 | `src/engineering/simulation/transport_budget.py:23` | `sort_keys=True, separators=(',',':'), ensure_ascii=True` | `allow_nan` absent | Explicit non-canonical escaping |
| 9 | `src/engineering/tooling/governance/change_history_migration.py:10` | `sort_keys=True, separators=(',',':'), allow_nan=False` | default `ensure_ascii=True` | Same as #2 |
| 10 | `src/engineering/tooling/governance/project_work_plan.py:213` | `sort_keys=True` | default separators, default `ensure_ascii=True`, `allow_nan` absent | Non-canonical separators and escaping |
| 11 | `src/engineering/tooling/governance/supplier_responsibility_gate.py:9` | `sort_keys=True, separators=(',',':'), allow_nan=False` | default `ensure_ascii=True` | Same as #2 |
| 12 | `src/engineering/tooling/pipeline/merge_assessment_batches.py:47` | `sort_keys=True, ensure_ascii=False` | default separators, `allow_nan` absent | Non-canonical separators |
| 13 | `src/engineering/tooling/publication/check_terminology.py:783` | `ensure_ascii=False, separators=(',',':')` | `sort_keys` absent, `allow_nan` absent | Unsorted keys; digest depends on insertion order |
| 14 | `src/engineering/tooling/studio/exchange_recipient_verifier.py:28` | `sort_keys=True, separators=(',',':'), ensure_ascii=False, allow_nan=False` | none — canonically equal | **Intentional**: `tests/local_exchange/test_engineering_studio.py` runs this module as a standalone stdlib-only script outside the checkout, so a package-relative import of `sha256_object` would break standalone execution |

## Test-local expected digests (4 sites)

These mirror the encoding of the module under test or of fixture data; they are
test-internal expectations, not production digest surfaces, and are likewise
left inline:

- `tests/platform/test_compatibility_matrix.py:16` — expected SHA for the
  compatibility payload produced by the module under test.
- `tests/platform/test_interoperability.py:92` — manifest digest expectation.
- `tests/simulation/diagnostic_peer_candidate.py:67` — description SHA embedded
  in the diagnostic peer record.
- `tests/simulation/test_host_resources.py:38` — `record_sha256` expectation
  paired with the host-resource record encoding.

## Re-migration procedure (when attempted)

1. For each site, enumerate every committed digest, manifest, drift-ledger entry,
   assessment pin or sealed record computed with the inline encoding of the
   hashed value.
2. Migrate the site to `sha256_object` (or `canonical_bytes` + `sha256_bytes`
   when only the encoding is needed) and recompute all dependents in the same
   wave; never re-pin a sealed record without the owning gate's review.
3. Add or update a regression test pinning old-vs-new digest agreement for
   ASCII, non-ASCII, nested and float inputs (the pattern used by the migration
   wave).
4. Run the affected pytest suites (`PYTHONPATH=src python -m unittest discover`
   from the repo root) and the inventory/assessment gates; confirm
   `--check`-style gates stay CURRENT.

Site 14 may migrate only together with resolving the standalone-script
constraint (e.g. a vendored single-file fallback or a packaging change),
otherwise the standalone-execution test fails.