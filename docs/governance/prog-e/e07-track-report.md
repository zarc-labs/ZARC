# E07 track report — Reliability, performance and portability

Programme E, track E07 (plan §7.7, Wave 1). Repository: zarc-labs/ZARC.
Branch `prog-e/e07-reliability-portability`, base `8101c5bd` (origin/main).
This report was created 2026-12-17 (TR-23 DOC/GOV gap: TR-20 found e07 had
an ownership declaration and qualification document but no track report).

## 1. Deliverables (all verified in-repo)

- `docs/governance/prog-e/e07-ownership.json` — ownership declaration
  (new-files-only track; base `8101c5bd`; declared 2026-12-16).
- `src/engineering/integration/e07_reference_host.py` — bounded
  measurement harness (commit `222ba984`).
- `tests/test_e07_reference_host.py` — smoke tests (9 tests at current
  HEAD after the #1371 schema revision).
- `docs/governance/prog-e/e07-reference-host-qualification.md` — the full
  qualification record: host facts, verbatim JSONL measurement records,
  measurement highlights, explicit limitations, portability matrix and
  area gates. **That document is the measurement evidence; every figure in
  it comes from the real recorded 2026-12-16 campaign run on Windows 11 /
  CPython 3.14.10. No number in this report is re-measured or invented.**

## 2. Merge and follow-up history (verified)

- ZARC PR **#1357** ("Programme E (E07): reliability, performance and
  portability — reference-host qualification"), merged
  2026-12-16T15:01:47Z as part of integration PR **#1363** (merge commit
  `96cd55d2` on main).
- Follow-up fix ZARC PR **#1371** ("disclose source revision provenance in
  E07 records and sealed recordings"), commit `5bff8f80` on branch
  `fix/e07-revision-state`, merged into ZARC `pre-main` (`8f4499ae`):
  records and sealed recordings now disclose `source_revision_state`
  (MEASURED vs PLACEHOLDER) and the record schema moved `/1` → `/2` with
  revision-identity validation; consumers and tests updated. This is the
  provenance-disclosure hardening recorded in the coordination ledger
  (TR-23 fix wave), not new qualification data.

## 3. Recorded outcome (from the qualification document)

- Measured on one reference host (Windows 11 build 10.0.26300, CPython
  3.14.10): 10/10 startup/shutdown cycles (median 0.6701 s); 50,000-row
  sealed recording (10,573,813 bytes, SHA-256 `759620a0…e29`); bounded
  200,000-row long run (~4.3 min, 42,561,172 bytes); interruption/recovery
  2/2 trials (interrupted files rejected, fresh-process recovery held).
- Campaign ran under heavy concurrent host load; loaded-host figures are
  recorded as such and must not be read as idle-host capability.

## 4. Gates

Recorded at execution time (verbatim in the qualification document §6):

- Targeted pytest on the pushed head `222ba984`: 7 passed (integrator
  standalone re-run, 17.09 s). The track's own full-suite background run
  was **NOT RUN to completion** — abandoned under concurrent host load
  rather than reported with partial or invented totals.
- Baseline expectation for any later full-suite run: exactly 2
  pre-existing failures (`tests/test_tooling_layout.py::test_inventory`,
  `::test_no_legacy_imports_or_script_references`); any failure outside
  E07-owned files requires a standalone re-run before attribution.

Fresh verification during this retroactive report (2026-12-17, worktree at
`5fa8d834`, not a new measurement campaign):

```text
PYTHONPATH=src python -B -m pytest tests/test_e07_reference_host.py -q
.........                                                                [100%]
9 passed in 5.08s
```

(9 tests — the two added by the #1371 revision-identity hardening.)

## 5. Honest gaps (named NOT RUN / PENDING, per the qualification document)

- UI responsiveness: NOT RUN — Playwright missing.
- Emulation-dependent checks: NOT RUN — QEMU system binaries missing.
- Linux/macOS portability: NOT RUN — no such reference hosts available.
- Multi-hour long-duration campaigns: PENDING — owner/integration scope
  (Wave 4); the ~10 minute hard bound forbids them in this track.
- Native/hardware recording volumes and sustained acquisition rates:
  PENDING — hardware prerequisites.

## 6. Integration items

- **Package-layering owner decision (open):** E07 imports
  `engineering.local_exchange.studio_recording` by design, so the controlled
  package-layering model must permit an `integration` → `local_exchange`
  edge. Per `e02-track-report.md` §4 this is an **explicit owner decision**;
  until the controlled documents are updated by their owners, the affected
  packaging-boundary reproducibility tests fail on branches adding these
  packages. This track deliberately did not edit those controlled
  documents.
- Quiet-host re-run recommended before any performance-budget decision
  consumes the loaded-host throughput figures.
- Any Linux/macOS reference host can run the same harness unchanged; only
  the portability matrix rows would change from NOT RUN to MEASURED.