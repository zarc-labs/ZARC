# H0 verification record


Commit pin: d34ab17b195993e79f27b2f5023728ada35da9a2
Status: integrated development procedure; historical execution evidence is on PR #316 at `97b58f50fc0a8017dc0d5674f4fa29441b4fdab1`; **system requirement acceptance NOT RUN**.

This directory holds the verification procedure and status for the H0 engineering
interoperability prototype. Generated evidence is not committed; it is written to
`build/h0/` and uploaded by CI.

## Recorded historical feasibility results

Source: [H0 CI run 47427465575](https://github.com/zarc-labs/ZARC/actions/runs/47427465575). The following results belong to the named historical development revision. See current CI for later revision-bound results.

| Item | Result | Evidence class |
| --- | --- | --- |
| H0-01 read-only offline inspection | PASS (synthetic) | SYNTHETIC_HOST |
| H0-02 refusal and reporting, 5 stimuli | PASS (5/5) | SYNTHETIC_HOST |
| H0-03 controlled change impact | PASS (oracle match) | SYNTHETIC_HOST |
| H0-04 disclosure control | PASS | SYNTHETIC_HOST |
| Package generation and offline verification | PASS | SYNTHETIC_HOST |
| Unit/integration suite | 58 tests pass | SYNTHETIC_HOST |
| Requirement acceptance | NOT RUN | — |

A PASS means the prototype behaved as specified in DD-007. It is not a product verdict,
not independent verification and not recipient acceptance.

## Procedure (implementation branch only)

```sh
python -m unittest discover -s tests/local_exchange -t . -v
python -m engineering.local_exchange demo
python -m engineering.local_exchange verify-package --package build/h0/package
```

Expected demo summary:

```
H0-01 PASS (oracle match: True)
H0-02 PASS (5/5 stimuli)
H0-03 PASS (oracle match: True)
H0-04 PASS
Traceability closure: BLOCKED (acceptance NOT RUN)
Package PKG-H0-<id> verification: PASS
Overall: PASS
```

`trace` exits 0 when validation passes even though closure is `BLOCKED`; `--strict`
exits 1 in that state by design. Closure cannot be complete while source evidence is
not run.

## Evidence produced

| File | Meaning |
| --- | --- |
| `build/h0/report.md` | human-readable execution report |
| `build/h0/execution-record.json` | machine-readable result with `acceptance_state: NOT RUN` |
| `build/h0/package/manifest.json` | C0 package identity, artifact digests, open items |
| `build/h0/package/README.md` | recipient-facing contents and limitations |
| `build/h0/mutations/` | per-stimulus working area; results are recorded in `execution-record.json` |

## Limitations

- Synthetic fixture and oracle share an author; independence is procedural only.
- No physical, SIL or HIL evidence.
- No independent reviewer or recipient decision.
- No performance, scale or concurrency measurement.
- Conformance is C0: no evidence identifier and no verdict is asserted.

## Re-verification

Re-run the procedure after any change to schemas, fixtures, engines, package format or
CLI, and update `docs/design/local-engineering/DD-006-requirement-allocation.csv` in the same change.
