# Sealed exchange-package pins for the 7.0.0 demonstration run

Commit pin: 3405d0461864b96f803c1029a6dc201d7c90207f
Stated at the revision the run executed against, per `run-manifest.json`.

This record exists because two retained reports in this run cannot carry their own pin line.
`artifacts/h0-package/README.md` and `artifacts/h0/package/README.md` are members of a sealed
exchange package: `src/engineering/local_exchange/package.py:108` writes them and `:292` registers
the result as artifact `ART-README` in the package manifest, whose digest `exchange verify-package`
and `exchange verify-archive` re-check. Writing a marker line into either file therefore destroys
the thing the package verifies.

## What was measured, on 2027-01-01, at the revision above

| Claim | Command | Observed |
| --- | --- | --- |
| A `Commit pin:` line inside a sealed member fails that package | `python -m engineering exchange verify-package --package artifacts/h0-package --json-out …` with the annotated README | `findings[0].code: ARTIFACT_DIGEST_MISMATCH`, `message: "README.md digest does not match the manifest"`, `integrity: FAIL`, `verdict: FAIL`, exit 1, 23 artifacts |
| The same failure applies to the in-report copy | same command against `artifacts/h0/package` | `ARTIFACT_DIGEST_MISMATCH`, `verdict: FAIL`, exit 1, package id `PKG-H0-53414C1F484F` |
| The failure is in the retained bytes, not in the verifier | `git show 0de83602^:…/h0-package/README.md \| sha256sum` → `743bc7bf0ce3…`, then restore both files to that blob and re-verify | `verdict: PASS`, `integrity: PASS`, `artifact_count: 23`, exit 0 for both package copies |
| The archive chain is intact after the restore | `python -m engineering exchange verify-archive --archive artifacts/h0-archive.bin --archive-sha256 d6b4020c6adb2c3ea17aca8075d0721704019ee565ee95ab1914f6ef21992b4f --manifest-sha256 357d0675e3525a6184fad9e34ac38bac8577e282ce008f69391ea272d1bb1112` | exit 0, `interpretation: PASS`, `restored_file_count: 24`, `restored_bytes: 55216`, embedded `verification.verdict: PASS`, `package_id: PKG-H0-62BFAB199E82`, `acceptance: NOT RUN`, `independent_review: NOT RUN` |
| The two paths are exempt and the governed denominator moved | `python -m engineering.tooling.verification.check_verification_commit_pins` | `verification reports examined: 33, exempt generator-owned: 3, unpinned: 0`; churn debt still 26 with 0 undeclared and 0 stale |

## What this record claims and does not claim

The two READMEs describe revision `3405d0461864b96f803c1029a6dc201d7c90207f` because the driver that
generated them ran at that commit; `run-manifest.json` records the same value as the run's
`zarc_revision`, and the package's own `verification.verifier.version` reads `7.0.0`.

Nothing here restates a verdict. `artifacts/package-verification.json` and
`artifacts/archive-verification.json` keep their bytes, and both commands above reproduce PASS from
the retained artifacts. The annotation that broke the seal was introduced by commit `0de83602` on
2027-01-01 and removed by the commit that adds this file; between those two commits the retained
demonstration package did not verify against its own manifest, and no test in the serial suite
noticed — the pin gate reads only for a marker line, and no gate reconciles a retained package with
its manifest digest. That gap is recorded as an open item rather than closed here.
